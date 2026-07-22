"""项目根级 conftest — YAML flow 自动发现 + Maestro 客户端 fixture。

YAML 自动发现:
  扫描 PROJECT_ROOT/flows/ 下所有 test_*.yaml，排除 common/config/debug，
  每个 YAML 文件自动注册为 pytest case，通过 m.run_flow() 执行。
  YAML 头部的 tags (smoke, static, dynamic, full) 映射为 pytest marker。

执行顺序控制:
  通过 YAML 头部的 order 字段控制（可选，默认 50）。
  或通过模块目录的默认优先级排序（login=10, home=30, account=80 等）。
  Python case 通过 @pytest.mark.order(N) 控制。
"""

import logging
import os
import sys
import time
from pathlib import Path

import pytest
import yaml as pyyaml

PROJECT_ROOT = Path(__file__).resolve().parent
FLOWS_DIR = PROJECT_ROOT / "flows"

sys.path.insert(0, str(PROJECT_ROOT / "pye2e"))

from lib.case_capture import (
    CapturePhase,
    capture_phase_screenshot,
    prepare_yaml_for_run,
    reset_step_screenshot_counter,
    screen_recording,
)
from lib.maestro import Maestro, MaestroError
from lib.platform_config import get_app_id, get_platform, is_ios
from lib.platform_filter import ANDROID_ONLY, IOS_ONLY, should_skip_platform
from lib.popup_handler import PopupHandler
from lib.report_utils import (
    clear_report_artifacts,
    finalize_report,
    get_run_lock_file,
    list_case_reports,
    merge_batch_report,
    promote_case_report,
    report_flow_count,
    resolve_report_dir,
    resolve_report_flow_name,
    resolve_serve_output_dir,
    slug_from_nodeid,
)

_BATCH_CASE_SLUGS: list[str] = []

APP_ID = get_app_id()
SERVE_URL = os.environ.get("MAESTRO_SERVE_URL", "http://localhost:9900")
_logger = logging.getLogger(__name__)

YAML_EXCLUDED_DIRS = {"common", "config", "debug"}

ENV_FILE = PROJECT_ROOT / ".env"


def _load_dotenv():
    """读取 .env 文件返回键值对字典，用于传给 maestro-runner run_flow。"""
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    platform = os.environ.get("MAESTRO_PLATFORM", env.get("MAESTRO_PLATFORM", "ios"))
    env["MAESTRO_PLATFORM"] = platform
    if os.environ.get("APP_ID"):
        env["APP_ID"] = os.environ["APP_ID"]
    elif platform == "android":
        env["APP_ID"] = env.get("APP_ID_ANDROID", "com.live.soulchill")
    else:
        env["APP_ID"] = env.get("APP_ID_IOS", "live.soulchill.ios")
    return env


FLOW_ENV = _load_dotenv()
for _env_key, _env_val in FLOW_ENV.items():
    os.environ.setdefault(_env_key, _env_val)

MODULE_ORDER = {
    "login": 10,
    "home": 30,
    "config_test": 50,
    "account": 80,
}
DEFAULT_ORDER = 50


# ── YAML 自动发现 ────────────────────────────────────────────


def _parse_yaml_header(yaml_path):
    """读取 YAML front matter，返回 (tags, order)。"""
    try:
        text = yaml_path.read_text(encoding="utf-8")
        header = pyyaml.safe_load(text.split("---", 1)[0])
        if isinstance(header, dict):
            tags = header.get("tags", [])
            order = header.get("order", None)
            return tags, order
    except Exception:
        pass
    return [], None


def _get_module_name(yaml_path):
    """获取 YAML 文件所属的模块目录名。"""
    try:
        rel = yaml_path.relative_to(FLOWS_DIR)
        return rel.parts[0] if len(rel.parts) > 1 else ""
    except ValueError:
        return ""


def _get_item_order(item):
    """获取 item 的排序优先级（数字越小越先执行）。"""
    if isinstance(item, YamlFlowItem):
        if item.yaml_order is not None:
            return item.yaml_order
        module = _get_module_name(item.yaml_path)
        return MODULE_ORDER.get(module, DEFAULT_ORDER)

    order_marker = item.get_closest_marker("order")
    if order_marker and order_marker.args:
        return order_marker.args[0]

    for module, priority in MODULE_ORDER.items():
        if module in item.nodeid:
            return priority
    return DEFAULT_ORDER


def _try_recover_wda(client):
    """尝试恢复 WDA 连接（case 失败后避免雪崩影响后续 case）。"""
    import time
    for attempt in range(3):
        try:
            result = client.health()
            if result.get("status") == "ok":
                return
        except Exception:
            pass
        time.sleep(2)


def _case_capture_name(node) -> str:
    yaml_path = getattr(node, "yaml_path", None)
    if yaml_path is not None:
        return Path(yaml_path).stem
    node_path = getattr(node, "path", None) or getattr(node, "fspath", None)
    if node_path is not None:
        return Path(str(node_path)).stem
    return slug_from_nodeid(node.nodeid)


def _promote_test_report(nodeid: str) -> None:
    """将 serve staging 归档到 reports/cases/<用例名>/。"""
    slug = slug_from_nodeid(nodeid)
    if os.environ.get("SC_BATCH_REPORT") == "1" and slug not in _BATCH_CASE_SLUGS:
        _BATCH_CASE_SLUGS.append(slug)
    try:
        client = Maestro(SERVE_URL)
        case_dir = promote_case_report(PROJECT_ROOT, nodeid, client)
        if case_dir:
            print(f"\n[report] Case '{slug}' -> {case_dir}/report.html")
    except Exception as exc:
        _logger.error("promote_case_report failed for %s: %s", nodeid, exc)


def _begin_case_report(m, node, case_name: str) -> None:
    reset_step_screenshot_counter()
    try:
        m.report_start(resolve_report_flow_name(node, project_root=PROJECT_ROOT))
    except Exception as exc:
        _logger.warning("report_start failed: %s", exc)
    capture_phase_screenshot(m, case_name, CapturePhase.BEFORE)


def _finish_case_report(m, case_name: str, *, failed: bool) -> None:
    if failed:
        capture_phase_screenshot(m, case_name, CapturePhase.ERROR, status="failed")
    else:
        capture_phase_screenshot(m, case_name, CapturePhase.AFTER)
    try:
        m.report_end("failed" if failed else "passed")
    except Exception as exc:
        _logger.warning("report_end failed: %s", exc)


def _wait_for_app_ready(m, *, text: str = "SoulChill", timeout_sec: int = 20) -> None:
    """启动 App 后做有上限的轮询等待，替代固定 sleep。"""
    deadline = time.monotonic() + timeout_sec
    last_exc: Exception | None = None

    while time.monotonic() < deadline:
        try:
            if m.wait_for(text, timeout=1000):
                return
        except Exception as exc:
            last_exc = exc
        time.sleep(0.5)

    hint = f"timeout waiting for '{text}' after app launch"
    if last_exc is not None:
        raise MaestroError(f"{hint}: {last_exc}") from last_exc
    raise MaestroError(hint)


class YamlFlowItem(pytest.Item):
    """一个 YAML flow 对应的 pytest item。"""

    def __init__(self, name, parent, yaml_path, yaml_tags, yaml_order=None):
        super().__init__(name, parent)
        self.yaml_path = yaml_path
        self.yaml_tags = yaml_tags
        self.yaml_order = yaml_order
        for tag in yaml_tags:
            self.add_marker(getattr(pytest.mark, tag))

    def runtest(self):
        client = Maestro(SERVE_URL, timeout=180)
        flow_name = resolve_report_flow_name(self, project_root=PROJECT_ROOT)
        case_name = _case_capture_name(self)
        report_dir = os.environ.get("MAESTRO_REPORT_DIR", "")
        exc_to_raise = None
        with screen_recording(report_dir, case_name):
            try:
                reset_step_screenshot_counter()
                try:
                    client.report_start(flow_name)
                except Exception:
                    pass
                capture_phase_screenshot(client, case_name, CapturePhase.BEFORE)
                tmp_yaml: Path | None = None
                try:
                    flow_path, tmp_yaml = prepare_yaml_for_run(self.yaml_path)
                    result = client.run_flow(flow_path, env=FLOW_ENV)
                except Exception as e:
                    capture_phase_screenshot(
                        client, case_name, CapturePhase.ERROR, status="failed"
                    )
                    try:
                        client.report_end("failed")
                    except Exception:
                        pass
                    _try_recover_wda(client)
                    exc_to_raise = YamlFlowError(str(e))
                else:
                    success = result.get("success", True)
                    if success:
                        capture_phase_screenshot(client, case_name, CapturePhase.AFTER)
                    else:
                        capture_phase_screenshot(
                            client, case_name, CapturePhase.ERROR, status="failed"
                        )
                    try:
                        client.report_end("passed" if success else "failed")
                    except Exception:
                        pass
                    if not success:
                        _try_recover_wda(client)
                        error = result.get("error", result.get("message", f"unknown error: {result}"))
                        exc_to_raise = YamlFlowError(error)
                finally:
                    if tmp_yaml is not None and tmp_yaml.exists():
                        tmp_yaml.unlink(missing_ok=True)
            finally:
                _promote_test_report(self.nodeid)
        if exc_to_raise:
            raise exc_to_raise

    def repr_failure(self, excinfo, style=None):
        return f"YAML flow failed: {self.yaml_path}\n{excinfo.value}"

    def reportinfo(self):
        rel = self.yaml_path.relative_to(PROJECT_ROOT)
        return str(rel), None, f"yaml::{rel}"


class YamlFlowError(Exception):
    pass


def pytest_collect_file(parent, file_path):
    """让 pytest 收集 flows/ 下的 YAML 文件。"""
    if file_path.suffix == ".yaml" and file_path.name.startswith("test_"):
        try:
            rel = file_path.relative_to(FLOWS_DIR)
            top_dir = rel.parts[0] if len(rel.parts) > 1 else ""
            if top_dir not in YAML_EXCLUDED_DIRS:
                return YamlFlowFile.from_parent(parent, path=file_path)
        except ValueError:
            pass
    return None


class YamlFlowFile(pytest.File):
    """收集单个 YAML flow 文件。"""

    def collect(self):
        tags, order = _parse_yaml_header(self.path)
        rel = self.path.relative_to(FLOWS_DIR)
        name = str(rel).replace("/", "::").replace(".yaml", "")
        yield YamlFlowItem.from_parent(
            self, name=name, yaml_path=self.path, yaml_tags=tags, yaml_order=order
        )


def pytest_collection_modifyitems(session, config, items):
    """按 order 排序，并按平台过滤 ios_only / android_only 用例。"""
    platform = get_platform()
    filtered: list = []
    for item in items:
        tags: list[str] = []
        if isinstance(item, YamlFlowItem):
            tags = list(item.yaml_tags)
        else:
            if item.get_closest_marker(IOS_ONLY):
                tags.append(IOS_ONLY)
            if item.get_closest_marker(ANDROID_ONLY):
                tags.append(ANDROID_ONLY)
        reason = should_skip_platform(tags, platform)
        if reason:
            item.add_marker(pytest.mark.skip(reason=reason))
        filtered.append(item)
    items[:] = filtered
    items.sort(key=lambda item: (_get_item_order(item), item.nodeid))


# ── Maestro 客户端 Fixture ───────────────────────────────────


def _configure_mjpeg_quality(wda_port: int = 8432):
    """提升 WDA MJPEG 录屏质量（用于视频录制，仅 iOS）。"""
    if not is_ios():
        return
    import requests as _req
    try:
        status = _req.get(f"http://localhost:{wda_port}/status", timeout=5).json()
        sid = status.get("sessionId") or ""
        if not sid:
            return
        _req.post(
            f"http://localhost:{wda_port}/session/{sid}/appium/settings",
            json={"settings": {
                "mjpegServerFramerate": 15,
                "mjpegServerScreenshotQuality": 75,
                "mjpegScalingFactor": 100,
            }},
            timeout=5,
        )
        _logger.info("MJPEG quality configured for recording: fps=15, quality=75, scale=100%%")
    except Exception as e:
        _logger.debug("MJPEG quality config skipped: %s", e)


@pytest.fixture(scope="session")
def m():
    """全局 Maestro 客户端，session 级别复用。"""
    client = Maestro(SERVE_URL, timeout=300)
    client.health()
    _configure_mjpeg_quality()
    return client


def pytest_sessionstart(session):
    """每次 pytest 开始前清空 staging 报告目录并锁定。"""
    global _BATCH_CASE_SLUGS
    _BATCH_CASE_SLUGS = []
    report_dir = resolve_report_dir(PROJECT_ROOT)
    os.environ.setdefault("MAESTRO_REPORT_DIR", str(report_dir))
    os.environ.setdefault("MAESTRO_SERVE_OUTPUT_DIR", str(resolve_serve_output_dir(PROJECT_ROOT)))
    if os.environ.get("MAESTRO_REPORT_NO_CLEAR") != "1":
        clear_report_artifacts(report_dir)
    lock = get_run_lock_file(PROJECT_ROOT)
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(str(os.getpid()), encoding="utf-8")
    _logger.info("pytest session start, staging report: %s", report_dir)


def pytest_sessionfinish(session, exitstatus):
    """session 结束时生成本次运行的 batch 报告，并汇总 cases 目录。"""
    lock = get_run_lock_file(PROJECT_ROOT)
    try:
        client = Maestro(SERVE_URL)
        report_dir = resolve_report_dir(PROJECT_ROOT)
        try:
            path = finalize_report(client, report_dir)
            print(f"\n[report] Session staging: {path}")
        except Exception as exc:
            _logger.warning("Session report finalize skipped: %s", exc)

        batch_dir_raw = os.environ.get("SC_BATCH_REPORT_DIR", "")
        if os.environ.get("SC_BATCH_REPORT") == "1" and batch_dir_raw and _BATCH_CASE_SLUGS:
            from pathlib import Path as _Path
            batch_dir = _Path(batch_dir_raw)
            if not batch_dir.is_absolute():
                batch_dir = PROJECT_ROOT / batch_dir
            merged = merge_batch_report(PROJECT_ROOT, batch_dir, _BATCH_CASE_SLUGS, client)
            if merged and (merged / "report.html").is_file():
                print(f"[report] Batch report ({len(_BATCH_CASE_SLUGS)} case(s)): {merged}/report.html")

        cases = [c for c in list_case_reports(PROJECT_ROOT) if c["has_html"]]
        if cases:
            print("[report] Case reports (reports/cases/):")
            for item in cases:
                title = f" ({item['title']})" if item.get("title") else ""
                print(f"  - {item['slug']}{title}: {item['path']}/report.html")
    except Exception as exc:
        _logger.error("Failed to generate report: %s", exc)
        print(f"\n[report] ERROR: {exc}")
    finally:
        if lock.exists():
            lock.unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def _report_flow(request, m):
    """每个测试自动 start/end report flow；开关打开时自动 before/after/error 截图。

    使用 app fixture 的用例：report_start 推迟到 app 前置（启 App + 关弹窗）完成之后，
    避免 stopApp / launchApp / wait / 弹窗探测 出现在用例 HTML 报告里。
    """
    if isinstance(request.node, YamlFlowItem):
        yield
        return
    uses_app = "app" in request.fixturenames
    case_name = _case_capture_name(request.node)
    if not uses_app:
        _begin_case_report(m, request.node, case_name)
    yield
    rep_call = getattr(request.node, "rep_call", None)
    rep_setup = getattr(request.node, "rep_setup", None)
    failed = (rep_call and rep_call.failed) or (rep_setup and rep_setup.failed)
    _finish_case_report(m, case_name, failed=failed)
    _promote_test_report(request.node.nodeid)


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """将测试结果附加到 item 供 _report_flow fixture 使用。"""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture(autouse=True)
def _screen_recording(request):
    """每个 test case 自动录屏（ffmpeg + WDA MJPEG 流，仅 iOS；受 CASE_RECORDING 控制）。"""
    if isinstance(request.node, YamlFlowItem):
        yield
        return

    report_dir = os.environ.get("MAESTRO_REPORT_DIR", "")
    case_name = _case_capture_name(request.node)
    with screen_recording(report_dir, case_name):
        yield


@pytest.fixture
def app(m, request):
    """每个 case 前重启 App 并等待加载完成（前置步骤不计入用例报告）。"""
    m.stop_app(APP_ID)
    m.launch_app(APP_ID)
    _wait_for_app_ready(m, text="SoulChill", timeout_sec=20)
    PopupHandler(m).dismiss_all()
    _begin_case_report(m, request.node, _case_capture_name(request.node))
    return m
