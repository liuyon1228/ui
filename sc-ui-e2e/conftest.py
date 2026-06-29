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
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml as pyyaml

PROJECT_ROOT = Path(__file__).resolve().parent
FLOWS_DIR = PROJECT_ROOT / "flows"

sys.path.insert(0, str(PROJECT_ROOT / "pye2e"))

from lib.maestro import Maestro, MaestroError
from lib.popup_handler import PopupHandler

APP_ID = "live.soulchill.ios"
SERVE_URL = os.environ.get("MAESTRO_SERVE_URL", "http://localhost:9900")
_WDA_PORT = int(os.environ.get("WDA_PORT", "8100"))
_WDA_MJPEG_PORT = int(os.environ.get("WDA_MJPEG_PORT", "9100"))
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
    return env


FLOW_ENV = _load_dotenv()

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
        try:
            client.report_start(self.name)
        except Exception:
            pass
        try:
            result = client.run_flow(str(self.yaml_path), env=FLOW_ENV)
        except Exception as e:
            try:
                client.report_screenshot(label=f"{self.name}-error", status="failed")
            except Exception:
                pass
            try:
                client.report_end("failed")
            except Exception:
                pass
            _try_recover_wda(client)
            raise YamlFlowError(str(e))
        success = result.get("success", True)
        try:
            client.report_end("passed" if success else "failed")
        except Exception:
            pass
        if not success:
            _try_recover_wda(client)
            error = result.get("error", result.get("message", f"unknown error: {result}"))
            raise YamlFlowError(error)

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
    """按 order 优先级排序所有 case（YAML + Python 统一排序）。"""
    items.sort(key=lambda item: (_get_item_order(item), item.nodeid))


# ── Maestro 客户端 Fixture ───────────────────────────────────


def _configure_mjpeg_quality(wda_port: int | None = None):
    """提升 WDA MJPEG 录屏质量（用于视频录制）。"""
    import requests as _req
    wda_port = wda_port or _WDA_PORT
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


@pytest.fixture(autouse=True)
def _report_flow(request, m):
    """每个测试自动 start/end report flow，失败时自动截图。"""
    if isinstance(request.node, YamlFlowItem):
        yield
        return
    try:
        m.report_start(request.node.nodeid)
    except Exception:
        pass
    yield
    rep_call = getattr(request.node, "rep_call", None)
    rep_setup = getattr(request.node, "rep_setup", None)
    failed = (rep_call and rep_call.failed) or (rep_setup and rep_setup.failed)
    status = "failed" if failed else "passed"
    if failed:
        try:
            m.report_screenshot(label=f"{request.node.name}-error", status="failed")
        except Exception:
            pass
    try:
        m.report_end(status)
    except Exception:
        pass


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """将测试结果附加到 item 供 _report_flow fixture 使用。"""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


def pytest_sessionfinish(session, exitstatus):
    """session 结束时生成最终报告（HTML + JSON + Allure）。"""
    try:
        client = Maestro(SERVE_URL)
        result = client.report_generate()
        if result.get("success"):
            report_dir = result.get("reportDir", "")
            print(f"\n[report] Generated at: {report_dir}")
            print(f"[report] HTML: {report_dir}/report.html")
    except Exception:
        pass


def _mjpeg_available() -> bool:
    try:
        s = socket.create_connection(("localhost", _WDA_MJPEG_PORT), timeout=1)
        s.close()
        return True
    except (ConnectionRefusedError, TimeoutError, OSError):
        return False


@pytest.fixture(autouse=True)
def _screen_recording(request):
    """每个 test case 自动录屏（ffmpeg + WDA MJPEG 流）。"""
    if isinstance(request.node, YamlFlowItem):
        yield
        return

    report_dir = os.environ.get("MAESTRO_REPORT_DIR", "")
    if not report_dir or not _mjpeg_available():
        yield
        return

    videos_dir = Path(report_dir) / "videos"
    videos_dir.mkdir(parents=True, exist_ok=True)
    safe_name = request.node.name.replace("/", "_").replace("::", "_")
    video_path = videos_dir / f"{safe_name}.mp4"

    cmd = [
        "ffmpeg", "-y",
        "-f", "mjpeg",
        "-i", f"http://localhost:{_WDA_MJPEG_PORT}",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-r", "15",
        "-preset", "ultrafast",
        "-crf", "28",
        str(video_path),
    ]
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        _logger.info("Screen recording started: %s (pid=%d)", video_path.name, proc.pid)
    except FileNotFoundError:
        _logger.warning("ffmpeg not found, skipping screen recording")
        yield
        return

    yield

    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()

    if video_path.exists() and video_path.stat().st_size > 0:
        _logger.info("Screen recording saved: %s (%.1f KB)", video_path.name, video_path.stat().st_size / 1024)
    else:
        _logger.warning("Screen recording failed or empty: %s", video_path.name)


@pytest.fixture
def app(m):
    """每个 case 前重启 App 并等待加载完成。"""
    m.stop_app(APP_ID)
    time.sleep(2)
    m.launch_app(APP_ID)
    time.sleep(3)
    m.wait_for("SoulChill", timeout=30000)
    PopupHandler(m).dismiss_all()
    return m
