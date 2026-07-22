"""Case 录制控制台 — FastAPI 后端。

提供设备截图 WebSocket 推送、操作执行+录制、代码导出等 API。

启动：
    cd auto-test
    python -m recorder.app [--port 3200] [--maestro-url http://localhost:9900]

浏览器：
    http://localhost:3200
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

import requests
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .recorder import Recorder, detect_wda_port, is_wda_ready, probe_wda_command_channel
from .element_picker import pick_element_at
from .codegen.case_import import import_case_file
from .codegen.yaml_gen import YamlCodeGen
from .codegen.pycase_gen import PycaseCodeGen
from .platform import default_app_id, get_platform, is_android, is_ios

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("recorder")

STATIC_DIR = Path(__file__).parent / "static"

rec: Recorder | None = None
_maestro_url = "http://localhost:9900"
_wda_port: int | None = None
_screen_cache: dict = {"b64": "", "ts": 0.0, "width": 0, "height": 0}
_source_cache: dict = {"xml": "", "ts": 0.0}
_SOURCE_CACHE_TTL = 10.0  # 秒（iOS / 主动刷新间隔）
_ANDROID_SOURCE_PICK_MAX_AGE = 45.0  # Android 点击拾取允许使用稍旧的 hierarchy
_ANDROID_SOURCE_FETCH_TIMEOUT = 8
_wda_port_cache: dict = {"port": 0, "ts": 0.0}
_WDA_PORT_CACHE_TTL = 20.0
_source_prefetch_stop = threading.Event()
_source_lock = threading.Lock()
_ws_clients: set[WebSocket] = set()

yaml_gen = YamlCodeGen()
pycase_gen = PycaseCodeGen()

_test_proc: subprocess.Popen | None = None
_test_log_path: str | None = None
_test_started_at: float = 0.0
_serve_was_stopped = False
_serve_proc: subprocess.Popen | None = None
_serve_restarting = False
_serve_restart_lock = threading.Lock()
_watchdog_stop = threading.Event()
_watchdog_fail_streak = 0
_watchdog_fail_threshold = 3
_watchdog_interval_sec = 30
_watchdog_cooldown_sec = 90
_last_serve_restart_at = 0.0

RECORDER_BUILD = "20260708-import-perf"

_LOG_IMPORTANT_RE = re.compile(
    r"PASSED|FAILED|ERROR|AssertionError|pytest|Report dir|Case HTML|Batch HTML|"
    r"✅|❌|🚀|🛑|════|Running all|exit code|\[report\]|"
    r"All E2E|tests failed|tests passed|warnings summary|short test summary|"
    r"FAILED |ERROR |::test_|collected \d+",
    re.I,
)
_LOG_NOISE_RE = re.compile(
    r"RequestsDependencyWarning|warnings\.warn\(|"
    r"level=info.*Closing TCP|Forwarded port \d+|"
    r"^INFO:\s+Started server|^INFO:\s+Waiting for application",
    re.I,
)
_LOG_WAIT_RE = re.compile(r"Waiting for|⏳", re.I)
_LOG_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}")


def _normalize_log_line(line: str) -> str:
    s = line.strip()
    s = _LOG_TS_RE.sub("", s).strip()
    return re.sub(r"\s+", " ", s)


def _extract_failure_summary(text: str, exit_code: int | None) -> str:
    if not text:
        return f"用例退出码 {exit_code}" if exit_code else "用例运行失败"
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    key_re = re.compile(
        r"FAILED|AssertionError|ERROR|Error:|E\s{2,}|pytest.*failed|exit code|"
        r"short test summary",
        re.I,
    )
    for line in reversed(lines):
        if key_re.search(line):
            return line[:240]
    return " · ".join(lines[-4:])[:240]


def _parse_test_progress(tail_raw: str, running: bool) -> dict:
    """从日志推断当前执行阶段，供前端展示进度。"""
    result: dict = {
        "phase": "init",
        "phase_label": "正在启动测试进程…" if running else "—",
        "current_case": "",
        "last_line": "",
        "pytest_started": False,
    }
    if not tail_raw:
        return result

    lines = [ln.strip() for ln in tail_raw.splitlines() if ln.strip()]
    if lines:
        result["last_line"] = lines[-1][:200]

    for line in reversed(lines):
        m = re.search(r"(\S+::test_\S+)\s+(PASSED|FAILED|ERROR|SKIPPED)", line)
        if m:
            result["current_case"] = m.group(1)
            break
        m2 = re.search(r"(pye2e/\S+::test_\S+)", line)
        if m2:
            result["current_case"] = m2.group(1)
            break

    text = tail_raw
    if re.search(r"Stopping maestro-runner|All E2E tests", text, re.I):
        result["phase"] = "finishing"
        result["phase_label"] = "正在收尾并生成报告…"
    elif result["current_case"] or re.search(r"::test_\w+", text):
        result["phase"] = "pytest"
        result["pytest_started"] = True
        short = result["current_case"].split("::")[-1] if result["current_case"] else ""
        result["phase_label"] = f"正在执行用例 {short or '…'}"
    elif re.search(r"Running all E2E|collected \d+ item", text, re.I):
        result["phase"] = "pytest_start"
        result["pytest_started"] = True
        result["phase_label"] = "pytest 已启动，准备执行用例…"
    elif re.search(r"maestro-runner serve is ready|serve is ready", text, re.I):
        result["phase"] = "serve_ready"
        result["phase_label"] = "设备桥接就绪，即将执行用例…"
    elif re.search(r"Waiting for maestro-runner", text, re.I):
        result["phase"] = "waiting_serve"
        result["phase_label"] = "等待设备连接（约 1–3 分钟，画面暂时不可用）…"
    elif re.search(r"Starting maestro-runner serve", text, re.I):
        result["phase"] = "starting_serve"
        result["phase_label"] = "正在启动设备自动化服务…"
    elif re.search(r"UI Server is ready", text, re.I):
        result["phase"] = "ui_ready"
        result["phase_label"] = "UI Server 就绪，正在连接设备…"
    elif re.search(r"Waiting for UI Server|Starting UI Server", text, re.I):
        result["phase"] = "ui_server"
        result["phase_label"] = "正在启动测试辅助服务…"
    elif running:
        result["phase_label"] = "正在初始化测试环境…"
    return result


def _analyze_failure(text: str, exit_code: int | None) -> dict:
    """归类失败原因并生成明确提示。"""
    summary = _extract_failure_summary(text, exit_code)
    hints: list[tuple[str, str]] = []
    checks = [
        (
            r"serve exited unexpectedly|maestro-runner serve failed|Error: APPLE_TEAM_ID",
            "serve_crash",
            "设备自动化服务启动失败。请确认 iPhone 已解锁、已信任电脑，执行 ./sc start 后重试。",
        ),
        (
            r"TimeoutError|timed out|Timeout \d+|Read timed out",
            "timeout",
            "执行超时：设备可能无响应或某步骤等待过久，请检查用例中的 sleep/等待时间。",
        ),
        (
            r"AssertionError|assert visible|assertVisible|Assertion failed",
            "assertion",
            "断言失败：页面上未找到预期元素，或应用状态与录制时不一致。",
        ),
        (
            r"Connection refused|ConnectionError|ECONNREFUSED|Cannot connect|"
            r"WDA|WebDriverAgent|lost connection",
            "connection",
            "设备/WDA 连接中断。请重新插拔数据线，运行 ./sc start 恢复后再试。",
        ),
        (
            r"File not found|No such file|not found:",
            "file_not_found",
            "用例文件或依赖路径不存在，请检查用例名与「用例目录」选择是否正确。",
        ),
        (
            r"ERROR collecting|ImportError|ModuleNotFoundError|SyntaxError",
            "import_error",
            "用例代码无法加载，请检查 Python 语法与依赖。",
        ),
        (
            r"FAILED|tests failed|E2E tests failed|short test summary",
            "test_failed",
            "用例执行未通过，请查看下方日志摘要与 HTML 报告中的截图。",
        ),
    ]
    for pattern, code, hint in checks:
        if re.search(pattern, text, re.I):
            hints.append((code, hint))

    if not hints and exit_code not in (None, 0):
        hints.append((
            "unknown",
            f"测试异常结束（退出码 {exit_code}）。请查看 logs/ 与 reports/ 下对应报告。",
        ))

    primary = hints[0] if hints else ("ok", "")
    return {
        "failure_reason": primary[0],
        "failure_hint": primary[1],
        "failure_summary": summary,
        "failure_details": [h[1] for h in hints[:4]],
    }


def _compact_test_log(text: str, max_lines: int = 72) -> tuple[str, int, int]:
    """压缩运行日志：去重、合并轮询行、保留关键信息。返回 (正文, 原始行数, 输出行数)。"""
    raw_lines = text.splitlines()
    raw_count = len([ln for ln in raw_lines if ln.strip()])
    out: list[str] = []
    prev_norm = ""
    wait_key = ""
    wait_line = ""
    wait_count = 0

    def flush_wait() -> None:
        nonlocal wait_key, wait_line, wait_count
        if not wait_key:
            return
        if wait_count > 2:
            out.append(f"{wait_line}  (重复 {wait_count} 次，已折叠)")
        elif wait_count == 2:
            out.extend([wait_line, wait_line])
        elif wait_count == 1:
            out.append(wait_line)
        wait_key = ""
        wait_line = ""
        wait_count = 0

    for line in raw_lines:
        stripped = line.rstrip()
        if not stripped:
            continue
        if _LOG_NOISE_RE.search(stripped):
            continue

        norm = _normalize_log_line(stripped)

        if _LOG_WAIT_RE.search(stripped):
            key = norm[:100]
            if key == wait_key:
                wait_count += 1
                continue
            flush_wait()
            wait_key = key
            wait_line = stripped
            wait_count = 1
            continue

        flush_wait()

        if norm == prev_norm and not _LOG_IMPORTANT_RE.search(stripped):
            continue
        prev_norm = norm
        out.append(stripped)

    flush_wait()

    if len(out) > max_lines:
        important = [ln for ln in out if _LOG_IMPORTANT_RE.search(ln)]
        rest = [ln for ln in out if ln not in important]
        budget = max_lines - len(important) - 1
        if budget > 8:
            out = important + ["… (中间日志已省略) …"] + rest[-budget:]
        else:
            out = (important + rest)[-max_lines:]

    compact = "\n".join(out)
    return compact, raw_count, len(out)
_session_state: dict = {"ready": False, "phase": "starting", "error": ""}
_session_lock = threading.Lock()


def _cached_wda_port() -> int:
    """缓存 WDA 端口探测结果，避免 health 轮询频繁 subprocess。"""
    now = time.time()
    if now - _wda_port_cache["ts"] < _WDA_PORT_CACHE_TTL and _wda_port_cache["port"]:
        return _wda_port_cache["port"]
    port = detect_wda_port()
    _wda_port_cache["port"] = port
    _wda_port_cache["ts"] = now
    return port


def _refresh_recorder_wda_port() -> int:
    """Re-detect WDA port and apply to recorder when maestro forwards a new port."""
    global rec
    if is_android():
        return 0
    port = _cached_wda_port()
    if rec is not None and rec._wda_port != port:
        logger.info("WDA port changed: %d -> %d", rec._wda_port, port)
        rec._wda_port = port
        rec._wda_base = f"http://localhost:{port}"
        rec._invalidate_session()
    return port


def _connectivity_status() -> tuple[bool, bool, int]:
    """Return (maestro_ok, driver_ok, wda_port)."""
    maestro_ok = False
    try:
        maestro_ok = requests.get(
            f"{_maestro_url.rstrip('/')}/health", timeout=5,
        ).ok
    except requests.RequestException:
        pass

    if is_android():
        driver_ok = maestro_ok
        if maestro_ok:
            try:
                resp = requests.get(f"{_maestro_url.rstrip('/')}/source", timeout=20)
                driver_ok = resp.ok and len(resp.text) > 50
            except requests.RequestException:
                driver_ok = False
        return maestro_ok, driver_ok, 0

    wda_port = _refresh_recorder_wda_port() if maestro_ok else (rec._wda_port if rec else detect_wda_port())
    sid = rec._sid if rec else ""
    wda_ok = probe_wda_command_channel(wda_port, sid) if maestro_ok else is_wda_ready(wda_port)
    return maestro_ok, wda_ok, wda_port


def _health_watchdog() -> None:
    """后台巡检：连续多次检测到 WDA 断开才重启 serve，避免瞬时抖动。"""
    global _watchdog_fail_streak, _last_serve_restart_at
    pytest_lock = _project_root() / "reports" / ".pytest_running"
    while not _watchdog_stop.wait(_watchdog_interval_sec):
        if pytest_lock.exists():
            continue
        if _serve_restarting:
            continue
        if _test_proc and _test_proc.poll() is None:
            _watchdog_fail_streak = 0
            continue
        if time.time() - _last_serve_restart_at < _watchdog_cooldown_sec:
            continue
        maestro_ok, wda_ok, port = _connectivity_status()
        if maestro_ok and wda_ok:
            _watchdog_fail_streak = 0
            continue
        _watchdog_fail_streak += 1
        logger.warning(
            "Watchdog: degraded (maestro=%s wda=%s port=%d, streak=%d/%d)",
            maestro_ok, wda_ok, port, _watchdog_fail_streak, _watchdog_fail_threshold,
        )
        if _watchdog_fail_streak < _watchdog_fail_threshold:
            continue
        _watchdog_fail_streak = 0
        try:
            with _serve_restart_lock:
                if _start_maestro_serve():
                    _last_serve_restart_at = time.time()
        except Exception as exc:
            logger.exception("Watchdog restart failed: %s", exc)


def _project_root() -> Path:
    return Path(__file__).parent.parent


def _ensure_pye2e_path() -> Path:
    root = _project_root()
    pye2e = root / "pye2e"
    pye2e_str = str(pye2e)
    if pye2e_str not in sys.path:
        sys.path.insert(0, pye2e_str)
    return root


_CATALOG_CACHE: dict = {"data": None, "sig": "", "ts": 0.0}
_CATALOG_TTL_SEC = 20.0

_CATALOG_DIRECTORIES = [
    {"id": "recorded", "label": "录制用例", "path": "pye2e/tests/recorded"},
    {"id": "auth", "label": "登录认证", "path": "pye2e/tests/auth"},
    {"id": "flows", "label": "YAML 流程", "path": "flows/recorded"},
    {"id": "all", "label": "全部 Python", "path": "pye2e/tests"},
]


def _catalog_scan_signature(root: Path) -> str:
    parts: list[str] = []
    for rel in ("pye2e/tests", "flows/recorded"):
        base = root / rel
        if not base.is_dir():
            continue
        try:
            parts.append(f"{rel}:{base.stat().st_mtime_ns}")
        except OSError:
            parts.append(rel)
    return "|".join(parts)


def _index_cases_by_dir(cases: list[dict], directories: list[dict]) -> dict[str, list[dict]]:
    indexed: dict[str, list[dict]] = {}
    for directory in directories:
        dir_path = directory["path"]
        if dir_path == "pye2e/tests":
            indexed[dir_path] = [c for c in cases if c.get("type") == "pycase"]
            continue
        prefix = dir_path if dir_path.endswith("/") else f"{dir_path}/"
        indexed[dir_path] = [
            c for c in cases
            if c.get("path") == dir_path or str(c.get("path", "")).startswith(prefix)
        ]
    return indexed


def _list_test_catalog(*, include_reports: bool = False) -> dict:
    """扫描可运行的用例目录与文件。"""
    root = _ensure_pye2e_path()
    directories = list(_CATALOG_DIRECTORIES)
    cases: list[dict] = []
    tests_root = root / "pye2e" / "tests"
    if tests_root.is_dir():
        for py in sorted(tests_root.rglob("test_*.py")):
            if py.name == "conftest.py":
                continue
            rel = py.relative_to(root).as_posix()
            cases.append({
                "name": py.stem,
                "path": rel,
                "type": "pycase",
                "dir": py.parent.relative_to(tests_root).as_posix() if py.parent != tests_root else "",
            })
    flows_dir = root / "flows" / "recorded"
    if flows_dir.is_dir():
        for yaml in sorted(flows_dir.glob("*.yaml")):
            rel = yaml.relative_to(root).as_posix()
            cases.append({"name": yaml.stem, "path": rel, "type": "yaml", "dir": "flows/recorded"})

    result: dict = {
        "directories": directories,
        "cases": cases,
        "cases_by_dir": _index_cases_by_dir(cases, directories),
    }
    if include_reports:
        reports: list[dict] = []
        cases_root = root / "reports" / "cases"
        if cases_root.is_dir():
            for child in sorted(cases_root.iterdir()):
                if not child.is_dir():
                    continue
                html = child / "report.html"
                reports.append({
                    "slug": child.name,
                    "path": str(child),
                    "has_html": html.is_file() and html.stat().st_size > 0,
                })
        result["reports"] = reports
    return result


def _get_test_catalog_cached(*, include_reports: bool = False) -> dict:
    root = _project_root()
    sig = _catalog_scan_signature(root)
    if include_reports:
        sig = f"{sig}|reports"
    now = time.time()
    cached = _CATALOG_CACHE.get("data")
    if (
        cached
        and _CATALOG_CACHE.get("sig") == sig
        and now - float(_CATALOG_CACHE.get("ts") or 0.0) < _CATALOG_TTL_SEC
        and (not include_reports or "reports" in cached)
    ):
        return cached
    data = _list_test_catalog(include_reports=include_reports)
    _CATALOG_CACHE["data"] = data
    _CATALOG_CACHE["sig"] = sig
    _CATALOG_CACHE["ts"] = now
    return data


def _parse_test_report_info(tail: str) -> dict:
    """从 run_e2e.sh 日志解析报告路径与 slug。"""
    report_dir = ""
    report_html = ""
    for line in tail.splitlines():
        text = line.strip()
        if text.startswith("Report dir:"):
            report_dir = text.split(":", 1)[1].strip().rstrip("/")
        elif text.startswith("Case HTML:") and "(未生成" not in text:
            report_html = text.split(":", 1)[1].strip()
        elif text.startswith("Batch HTML:"):
            report_html = text.split(":", 1)[1].strip()

    report_slug = ""
    if report_html and "reports/cases" in report_html:
        report_slug = Path(report_html).parent.name
    elif report_dir and "reports/cases" in report_dir:
        report_slug = Path(report_dir).name

    root = _project_root()
    has_html = bool(
        report_slug
        and (root / "reports" / "cases" / report_slug / "report.html").is_file()
    )
    return {
        "report_dir": report_dir,
        "report_html": report_html,
        "report_slug": report_slug,
        "report_url": f"/api/report/view/{report_slug}" if has_html else "",
        "has_report": has_html,
    }


def _case_report_dir(slug: str) -> Path | None:
    if not slug or ".." in slug or "/" in slug or "\\" in slug:
        return None
    case_dir = (_project_root() / "reports" / "cases" / slug).resolve()
    cases_root = (_project_root() / "reports" / "cases").resolve()
    if not str(case_dir).startswith(str(cases_root)):
        return None
    return case_dir if case_dir.is_dir() else None


def _load_dotenv_vars() -> dict[str, str]:
    env_file = _project_root() / ".env"
    result: dict[str, str] = {}
    if not env_file.exists():
        return result
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key.strip()] = value.strip()
    return result


def _maestro_bin() -> str:
    local = _project_root() / "bin" / "maestro-runner"
    return str(local) if local.exists() else "maestro-runner"


def _kill_serve_ports() -> None:
    """Free maestro-runner / WDA / MJPEG ports before (re)starting serve."""
    for port in (9900, 8282, 8386, 8432, 9100):
        try:
            subprocess.run(
                [
                    "sh", "-c",
                    f"lsof -tiTCP:{port} -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null || true",
                ],
                timeout=5,
                check=False,
            )
        except subprocess.SubprocessError as exc:
            logger.warning("Failed to free port %d: %s", port, exc)
    try:
        subprocess.run(
            ["pkill", "-f", "maestro-runner.*serve"],
            capture_output=True, timeout=5, check=False,
        )
        subprocess.run(
            ["pkill", "-f", "xcodebuild.*WebDriverAgent"],
            capture_output=True, timeout=5, check=False,
        )
    except subprocess.SubprocessError as exc:
        logger.warning("Failed to pkill maestro-runner/xcodebuild: %s", exc)


def _wait_maestro_ready(timeout_s: int = 180) -> bool:
    """Wait until maestro-runner health AND driver are ready."""
    url = f"{_maestro_url.rstrip('/')}/health"
    deadline = time.time() + timeout_s
    if is_android():
        while time.time() < deadline:
            try:
                if requests.get(url, timeout=5).ok:
                    src = requests.get(f"{_maestro_url.rstrip('/')}/source", timeout=30)
                    if src.ok and len(src.text) > 50:
                        return True
            except requests.RequestException:
                pass
            time.sleep(3)
        return False
    while time.time() < deadline:
        try:
            resp = requests.get(url, timeout=5)
            if resp.ok:
                port = detect_wda_port()
                if is_wda_ready(port):
                    time.sleep(3)
                    if probe_wda_command_channel(port):
                        return True
        except requests.RequestException:
            pass
        time.sleep(3)
    return False


def _reconnect_recorder_session() -> None:
    global rec
    if rec is None:
        return
    if is_android():
        try:
            rec.ensure_session(rec.app_id or default_app_id())
            logger.info("Recorder reconnected (Android maestro)")
        except Exception as exc:
            logger.warning("Android reconnect failed: %s", exc)
        return
    for attempt in range(3):
        try:
            port = detect_wda_port()
            rec._wda_port = port
            rec._wda_base = f"http://localhost:{port}"
            rec._invalidate_session()
            _invalidate_source_cache()
            rec.ensure_session(rec.app_id or "live.soulchill.ios")
            rec.configure_mjpeg()
            time.sleep(2)
            logger.info("Recorder reconnected (wda=%d)", port)
            return
        except Exception as exc:
            logger.warning("Reconnect attempt %d failed: %s", attempt + 1, exc)
            time.sleep(3)


def _start_maestro_serve() -> bool:
    """Start maestro-runner serve and reconnect recorder."""
    global _serve_proc, _serve_was_stopped

    root = _project_root()
    dotenv = _load_dotenv_vars()
    env = os.environ.copy()
    platform = get_platform()
    env["MAESTRO_PLATFORM"] = platform
    for key in ("APPLE_TEAM_ID", "MAESTRO_WDA_BUNDLE_ID", "WDA_PORT", "IOS_DEVICE_UDID", "ANDROID_DEVICE_UDID"):
        if dotenv.get(key):
            env[key] = dotenv[key]
    env.setdefault("MAESTRO_WDA_BUNDLE_ID", "dev.yongliu.WebDriverAgentRunner")
    team_id = env.get("APPLE_TEAM_ID", "G2CZHBTNV9")
    device_udid = env.get("IOS_DEVICE_UDID", "") if is_ios() else env.get("ANDROID_DEVICE_UDID", "")

    logs_dir = root / "logs"
    logs_dir.mkdir(exist_ok=True)
    log_path = logs_dir / "maestro-serve.log"
    bin_dir = root / "bin"
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

    _kill_serve_ports()
    time.sleep(2)

    serve_cmd = [
        _maestro_bin(), "--platform", platform,
    ]
    if device_udid:
        serve_cmd.extend(["--device", device_udid])
    if is_ios():
        serve_cmd.extend(["--team-id", team_id])
    serve_cmd.extend([
        "serve", "--port", "9900", "--output", "reports/recorder_session",
    ])

    with open(log_path, "a", encoding="utf-8") as log_f:
        _serve_proc = subprocess.Popen(
            serve_cmd,
            cwd=str(root),
            env=env,
            stdout=log_f,
            stderr=subprocess.STDOUT,
        )
    logger.info("Starting maestro-runner serve (PID %d)", _serve_proc.pid)
    if not _wait_maestro_ready():
        logger.error("maestro-runner serve failed to become ready (health or WDA)")
        return False

    _serve_was_stopped = False
    _reconnect_recorder_session()
    logger.info("maestro-runner serve ready")
    return True


def _schedule_serve_restart() -> None:
    global _serve_restarting
    if _serve_restarting or not _serve_was_stopped:
        return
    _serve_restarting = True

    def _worker() -> None:
        global _serve_restarting
        try:
            with _serve_restart_lock:
                _start_maestro_serve()
        except Exception as exc:
            logger.exception("Serve restart failed: %s", exc)
        finally:
            _serve_restarting = False

    threading.Thread(target=_worker, daemon=True, name="serve-restart").start()


def _stop_maestro_serve():
    """Kill any running maestro-runner serve to free the port for run_e2e.sh."""
    global _serve_was_stopped, _serve_proc
    _serve_was_stopped = True
    try:
        _kill_serve_ports()
        logger.info("Stopped maestro-runner serve for test run")
        _serve_proc = None
        time.sleep(2)
    except subprocess.SubprocessError as exc:
        logger.warning("Failed to stop serve: %s", exc)


def _init_recorder_session() -> None:
    """后台初始化 WDA 会话与 MJPEG，避免阻塞 HTTP 服务启动。"""
    global _session_state
    if rec is None:
        return
    try:
        with _session_lock:
            _session_state["phase"] = "wda_session"
            _session_state["error"] = ""
        app_id = rec.app_id or default_app_id()
        rec.ensure_session(app_id, force_launch=False)
        with _session_lock:
            _session_state["phase"] = "mjpeg" if is_ios() else "ready"
        if is_ios():
            rec.configure_mjpeg()
        with _session_lock:
            _session_state["ready"] = True
            _session_state["phase"] = "ready"
        logger.info(
            "Recorder session ready (platform=%s, maestro=%s, wda=%s)",
            get_platform(), _maestro_url, getattr(rec, "_wda_port", 0) or "n/a",
        )
    except Exception as exc:
        with _session_lock:
            _session_state["error"] = str(exc)
            _session_state["phase"] = "error"
        logger.exception("Recorder session init failed")


def _prefetch_source_loop() -> None:
    """后台刷新 UI source 缓存，减少点击时同步等待。"""
    interval = 6.0 if is_android() else 4.0
    while not _source_prefetch_stop.wait(interval):
        if rec is None:
            continue
        now = time.time()
        ttl = _SOURCE_CACHE_TTL * 0.7
        if now - _source_cache["ts"] < ttl:
            continue
        try:
            timeout = _ANDROID_SOURCE_FETCH_TIMEOUT if is_android() else 20
            with _source_lock:
                xml = rec.source(timeout=timeout)
                if xml:
                    _source_cache["xml"] = xml
                    _source_cache["ts"] = time.time()
        except Exception as exc:
            logger.debug("Source prefetch skipped: %s", exc)


@asynccontextmanager
async def lifespan(application: FastAPI):
    global rec, _session_state
    rec = Recorder(maestro_url=_maestro_url, wda_port=_wda_port)
    _session_state = {"ready": False, "phase": "starting", "error": ""}
    init_thread = threading.Thread(
        target=_init_recorder_session, daemon=True, name="session-init",
    )
    init_thread.start()
    logger.info("Recorder HTTP ready; session init in background (maestro=%s)", _maestro_url)
    _source_prefetch_stop.clear()
    prefetch = threading.Thread(target=_prefetch_source_loop, daemon=True, name="source-prefetch")
    prefetch.start()
    _watchdog_stop.clear()
    watchdog = threading.Thread(target=_health_watchdog, daemon=True, name="health-watchdog")
    watchdog.start()
    yield
    _source_prefetch_stop.set()
    _watchdog_stop.set()
    logger.info("Recorder backend shutting down")


app = FastAPI(title="Case Recorder", lifespan=lifespan)


# ── Static files ────────────────────────────────────────────

@app.get("/")
async def index():
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ── WebSocket: screen stream ────────────────────────────────

def _png_to_jpeg(png_bytes: bytes, quality: int = 55, scale: float = 0.6) -> bytes:
    """PNG → 缩放 → JPEG 压缩。scale < 1.0 时缩小分辨率以加速传输。"""
    try:
        from PIL import Image as PILImage
        img = PILImage.open(io.BytesIO(png_bytes))
        if scale < 1.0:
            new_w = int(img.width * scale)
            new_h = int(img.height * scale)
            img = img.resize((new_w, new_h), PILImage.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=quality)
        return buf.getvalue()
    except ImportError:
        return png_bytes


_WDA_MJPEG_URL = "http://localhost:9100"


async def _mjpeg_proxy_generator():
    """代理 WDA 原生 MJPEG 流（~15fps，设备端直接生成）。"""
    import httpx
    async with httpx.AsyncClient(timeout=httpx.Timeout(connect=5.0, read=None, write=None, pool=None)) as client:
        try:
            async with client.stream("GET", _WDA_MJPEG_URL) as resp:
                async for chunk in resp.aiter_bytes(chunk_size=65536):
                    yield chunk
        except Exception as e:
            logger.warning("WDA MJPEG proxy error: %s", e)


async def _mjpeg_fallback_generator():
    """回退方案：轮询截图 + JPEG 压缩。"""
    BOUNDARY = b"--frame\r\n"
    loop = asyncio.get_event_loop()
    consecutive_errors = 0
    while True:
        try:
            raw = await loop.run_in_executor(None, rec.screenshot_raw)
            jpeg = await loop.run_in_executor(None, _png_to_jpeg, raw)
            consecutive_errors = 0
            yield (
                BOUNDARY
                + b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(jpeg)}\r\n".encode()
                + b"\r\n"
                + jpeg
                + b"\r\n"
            )
            await asyncio.sleep(0.12)
        except Exception as e:
            consecutive_errors += 1
            logger.warning("MJPEG fallback frame error (%d): %s", consecutive_errors, e)
            await asyncio.sleep(min(2.0 * consecutive_errors, 8.0))


def _check_wda_mjpeg() -> bool:
    """检查 WDA MJPEG 端口是否可用。"""
    import socket
    try:
        s = socket.create_connection(("localhost", 9100), timeout=1)
        s.close()
        return True
    except (ConnectionRefusedError, TimeoutError, OSError):
        return False


@app.get("/api/mjpeg")
async def mjpeg_stream():
    """MJPEG 视频流。iOS 优先 WDA MJPEG；Android 及回退使用截图轮询。"""
    if is_ios() and _check_wda_mjpeg():
        logger.info("Using WDA native MJPEG stream (port 9100)")
        # WDA advertises boundary=--BoundaryString but frames use delimiter
        # "--BoundaryString" → MIME boundary param must be "BoundaryString".
        return StreamingResponse(
            _mjpeg_proxy_generator(),
            media_type="multipart/x-mixed-replace; boundary=BoundaryString",
        )
    logger.info("WDA MJPEG not available, falling back to screenshot polling")
    return StreamingResponse(
        _mjpeg_fallback_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.websocket("/ws/screen")
async def ws_screen(ws: WebSocket):
    """WebSocket 屏幕流（保留兼容）。"""
    await ws.accept()
    _ws_clients.add(ws)
    logger.info("WebSocket client connected (%d total)", len(_ws_clients))
    try:
        while True:
            try:
                raw = await asyncio.get_event_loop().run_in_executor(None, rec.screenshot_raw)
                jpeg = await asyncio.get_event_loop().run_in_executor(None, _png_to_jpeg, raw)
                b64 = base64.b64encode(jpeg).decode("ascii")
                w, h = await asyncio.get_event_loop().run_in_executor(None, rec.window_size)
                _screen_cache["b64"] = b64
                _screen_cache["ts"] = time.time()
                _screen_cache["width"] = w
                _screen_cache["height"] = h
                await ws.send_json({
                    "type": "frame",
                    "image": b64,
                    "format": "jpeg",
                    "width": w,
                    "height": h,
                })
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.warning("Screenshot error: %s", e)
                await ws.send_json({"type": "error", "message": str(e)})
            await asyncio.sleep(0.15)
    finally:
        _ws_clients.discard(ws)
        logger.info("WebSocket client disconnected (%d remaining)", len(_ws_clients))


@app.get("/api/screen/jpeg")
async def api_screen_jpeg(fast: int = Query(0)):
    """Single-frame JPEG for browsers that cannot use MJPEG img or WebSocket."""
    if not _session_state.get("ready"):
        phase = _session_state.get("phase", "starting")
        err = _session_state.get("error", "")
        if phase == "error":
            return JSONResponse(status_code=503, content={"error": err or "session init failed", "phase": phase})
        return JSONResponse(
            status_code=503,
            content={"error": "session initializing", "phase": phase},
        )
    loop = asyncio.get_event_loop()
    quality, scale = (50, 0.55) if fast else (60, 0.75)
    if is_android():
        quality, scale = (40, 0.48) if fast else (50, 0.58)
    try:
        raw = await loop.run_in_executor(None, rec.screenshot_raw)
        jpeg = await loop.run_in_executor(None, _png_to_jpeg, raw, quality, scale)
        return Response(
            content=jpeg,
            media_type="image/jpeg",
            headers={"Cache-Control": "no-store"},
        )
    except Exception as e:
        logger.warning("screen/jpeg error: %s", e)
        return JSONResponse(status_code=502, content={"error": str(e)})


# ── Device info ─────────────────────────────────────────────

@app.get("/api/device")
async def api_device():
    try:
        info = await asyncio.get_event_loop().run_in_executor(None, rec.device_info)
        return info
    except Exception as e:
        return JSONResponse(status_code=502, content={"error": str(e)})


@app.get("/api/ping")
async def api_ping():
    """轻量探活：HTTP 已监听即可，不等待 WDA 会话。"""
    return {
        "status": "ok",
        "build": RECORDER_BUILD,
        "ready": _session_state.get("ready", False),
        "phase": _session_state.get("phase", "starting"),
    }


@app.get("/api/ready")
async def api_ready():
    """会话就绪状态，供前端与启动脚本轮询。"""
    return {
        "ready": _session_state.get("ready", False),
        "phase": _session_state.get("phase", "starting"),
        "error": _session_state.get("error", ""),
        "build": RECORDER_BUILD,
    }


@app.get("/api/bootstrap")
async def api_bootstrap():
    """页面首屏一次拉取：步骤、录制状态、用例目录（缓存）、就绪状态。"""
    device: dict = {}
    if rec is not None and _session_state.get("ready"):
        loop = asyncio.get_event_loop()
        try:
            device = await asyncio.wait_for(
                loop.run_in_executor(None, rec.device_info),
                timeout=2.0,
            )
        except asyncio.TimeoutError:
            device = {"pending": True}
        except Exception as exc:
            device = {"error": str(exc)}
    return {
        "ready": _session_state.get("ready", False),
        "phase": _session_state.get("phase", "starting"),
        "error": _session_state.get("error", ""),
        "build": RECORDER_BUILD,
        "platform": get_platform(),
        "device": device,
        "steps": rec.get_steps() if rec else [],
        "is_recording": rec.is_recording if rec else False,
        "catalog": _get_test_catalog_cached(),
    }


@app.get("/api/health")
async def api_health():
    try:
        h = await asyncio.get_event_loop().run_in_executor(None, rec.health)
        return {
            "status": "ok",
            "maestro": h,
            "ready": _session_state.get("ready", False),
            "phase": _session_state.get("phase", "starting"),
            "build": RECORDER_BUILD,
        }
    except Exception as e:
        return JSONResponse(status_code=502, content={"error": str(e)})


@app.get("/api/connection/health")
async def api_connection_health():
    """Full-stack connectivity check for frontend watchdog."""
    maestro_ok, wda_ok, wda_port = _connectivity_status()
    test_running = bool(_test_proc and _test_proc.poll() is None)
    ok = maestro_ok and wda_ok
    return {
        "ok": ok,
        "maestro": maestro_ok,
        "wda": wda_ok,
        "driver": wda_ok,
        "platform": get_platform(),
        "wda_port": wda_port,
        "serve_stopped": _serve_was_stopped,
        "serve_restarting": _serve_restarting,
        "test_running": test_running,
        "needs_recovery": not ok and not test_running and not _serve_restarting,
    }


# ── Recording control ──────────────────────────────────────

@app.post("/api/record/start")
async def api_record_start(body: dict = {}):
    app_id = body.get("app_id", "")
    clear_steps = body.get("clear_steps", True)
    rec.start(app_id=app_id, clear_steps=clear_steps)
    return {
        "status": "recording",
        "app_id": rec.app_id,
        "steps": rec.get_steps(),
        "is_recording": rec.is_recording,
    }


@app.post("/api/record/clear")
async def api_record_clear():
    rec.clear_steps()
    return {"success": True, "steps": rec.get_steps(), "is_recording": rec.is_recording}


@app.post("/api/record/import")
async def api_record_import(body: dict):
    """从已有 YAML / Python 用例回填录制步骤。"""
    path = (body.get("path") or "").strip()
    full_path = _resolve_case_file_path(path)
    if full_path is None:
        return JSONResponse(
            status_code=404,
            content={"success": False, "error": f"Case file not found: {path}"},
        )
    try:
        imported = import_case_file(full_path)
    except (ValueError, yaml.YAMLError, OSError) as exc:
        logger.exception("Failed to import case: %s", path)
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": str(exc)},
        )

    steps = imported.get("steps") or []
    if not steps:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": "用例文件中未解析到可编辑步骤",
                "warnings": imported.get("warnings") or [],
            },
        )

    rec.load_steps(steps, stop_recording=True)
    case_title = imported.get("case_title") or ""
    app_id = imported.get("app_id") or ""
    if app_id and app_id not in ("${APP_ID}", "APP_ID"):
        rec.app_id = app_id

    case_slug = full_path.stem
    loop = asyncio.get_event_loop()
    code_yaml, code_pycase = await asyncio.gather(
        loop.run_in_executor(
            None,
            lambda: yaml_gen.generate(rec.steps, rec.app_id, case_title=case_title),
        ),
        loop.run_in_executor(
            None,
            lambda: pycase_gen.generate(
                rec.steps, rec.app_id, case_title=case_title, case_slug=case_slug,
            ),
        ),
    )

    return {
        "success": True,
        "path": path,
        "steps": rec.get_steps(),
        "step_count": len(rec.steps),
        "case_title": case_title,
        "app_id": rec.app_id,
        "is_recording": rec.is_recording,
        "warnings": imported.get("warnings") or [],
        "code_yaml": code_yaml,
        "code_pycase": code_pycase,
    }


@app.post("/api/record/stop")
async def api_record_stop():
    rec.stop()
    return {"status": "stopped", "steps": len(rec.steps)}


@app.get("/api/record/steps")
async def api_record_steps():
    return {"steps": rec.get_steps(), "is_recording": rec.is_recording}


@app.delete("/api/record/steps/{index}")
async def api_record_delete_step(index: int):
    ok = rec.delete_step(index)
    return {"success": ok, "steps": rec.get_steps()}


@app.put("/api/record/steps/{index}")
async def api_record_update_step(index: int, body: dict):
    ok = rec.update_step(index, body)
    return {"success": ok, "steps": rec.get_steps()}


@app.post("/api/record/steps/{index}/insert")
async def api_record_insert_step(index: int, body: dict):
    action = body.get("action", "sleep")
    locator = body.get("locator", {})
    params = body.get("params", {})
    ok = rec.insert_step(index, action, locator, params)
    return {"success": ok, "steps": rec.get_steps()}


@app.post("/api/record/steps/move")
async def api_record_move_step_post(body: dict):
    from_index = body.get("from_index")
    to_index = body.get("to_index")
    if from_index is None or to_index is None:
        return {
            "success": False,
            "error": "from_index and to_index required",
            "steps": rec.get_steps(),
        }
    ok = rec.move_step(int(from_index), int(to_index))
    return {"success": ok, "steps": rec.get_steps()}


@app.put("/api/record/steps/{index}/move")
async def api_record_move_step(index: int, body: dict):
    to_index = body.get("to_index")
    if to_index is None:
        return {"success": False, "error": "to_index required", "steps": rec.get_steps()}
    ok = rec.move_step(index, int(to_index))
    return {"success": ok, "steps": rec.get_steps()}


# ── Actions (execute + record) ──────────────────────────────

def _invalidate_source_cache():
    with _source_lock:
        _source_cache["ts"] = 0.0


def _get_cached_source(*, force: bool = False, timeout: int = 15, for_pick: bool = False) -> str:
    """获取当前的 source XML（优先用缓存）。"""
    now = time.time()
    if is_android() and for_pick:
        max_age = _ANDROID_SOURCE_PICK_MAX_AGE
        fetch_timeout = _ANDROID_SOURCE_FETCH_TIMEOUT
    else:
        max_age = _SOURCE_CACHE_TTL
        fetch_timeout = timeout
    with _source_lock:
        xml = _source_cache.get("xml", "")
        age = now - _source_cache["ts"]
        if xml and not force and age < max_age:
            return xml
        try:
            fresh = rec.source(timeout=fetch_timeout)
            if fresh:
                _source_cache["xml"] = fresh
                _source_cache["ts"] = time.time()
                return fresh
        except Exception:
            pass
        return xml


def _pick_at_coords(x_pct: float, y_pct: float) -> dict:
    xml = _get_cached_source(for_pick=True)
    if not xml:
        raise RuntimeError("UI hierarchy unavailable (maestro /source failed)")
    if rec._screen_size:
        w, h = rec._screen_size
    else:
        w, h = rec.window_size()
    return pick_element_at(xml, x_pct, y_pct, w, h)


def _locator_from_pick(pick: dict, strategy: dict | None = None) -> dict:
    if strategy and strategy.get("type") and strategy.get("value"):
        locator = {strategy["type"]: strategy["value"]}
        if strategy.get("index") is not None:
            locator["index"] = strategy["index"]
        return locator
    strategies = pick.get("strategies") or []
    best = next((s for s in strategies if s.get("recommended")), strategies[0] if strategies else None)
    if not best:
        return {}
    locator = {best["type"]: best["value"]}
    if best.get("index") is not None:
        locator["index"] = best["index"]
    return locator


_pending_suggestions: dict = {"suggestions": [], "page_ids": [], "ready": True}


def _schedule_assert_detection(before_xml: str) -> None:
    """后台异步检测页面变化，结果写入 _pending_suggestions 供前端轮询。"""
    loop = asyncio.get_event_loop()
    _pending_suggestions["ready"] = False

    async def _detect_async():
        def _detect():
            after_xml = rec._snapshot_source()
            _source_cache["xml"] = after_xml
            _source_cache["ts"] = time.time()
            suggestions = rec.detect_page_change(before_xml, after_xml)
            page_ids = rec.extract_page_ids(after_xml)
            return suggestions, page_ids
        suggestions, page_ids = await loop.run_in_executor(None, _detect)
        _pending_suggestions["suggestions"] = suggestions
        _pending_suggestions["page_ids"] = page_ids
        _pending_suggestions["ready"] = True
        if suggestions:
            logger.info("Page change detected: %d new elements suggested", len(suggestions))

    asyncio.ensure_future(_detect_async())


async def _run_with_page_change(action_fn) -> tuple:
    """执行操作并异步检测页面变化。返回 (step, suggestions, page_ids)。"""
    before_xml = _source_cache.get("xml", "")
    loop = asyncio.get_event_loop()
    step = await loop.run_in_executor(None, action_fn)
    _invalidate_source_cache()
    _schedule_assert_detection(before_xml)
    return step, [], []


@app.post("/api/action/tap-at")
async def api_action_tap_at(body: dict):
    """Android 优化：坐标拾取 + tap 合并为单次请求，减少点击延迟。"""
    if not _session_state.get("ready"):
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "session initializing"},
        )
    x_pct = float(body.get("x_pct", 50.0))
    y_pct = float(body.get("y_pct", 50.0))
    long_press = body.get("long_press", False)
    fallback_point = body.get("fallback_point") or f"{x_pct:.0f}%,{y_pct:.0f}%"
    client_pick = body.get("pick")
    strategy = body.get("strategy")

    def _run():
        pick = client_pick if client_pick and client_pick.get("strategies") else _pick_at_coords(x_pct, y_pct)
        locator = _locator_from_pick(pick, strategy)
        step = rec.do_tap(locator, long_press=long_press, fallback_point=fallback_point)
        return step, pick

    before_xml = _source_cache.get("xml", "")
    try:
        step, pick = await asyncio.get_event_loop().run_in_executor(None, _run)
        _invalidate_source_cache()
        # 与 swipe/back/input 一致：后台异步算断言建议，前端轮询 /api/action/suggestions
        _schedule_assert_detection(before_xml)
        return {
            "success": True,
            "pick": pick,
            "step": step.to_dict(),
            "steps": rec.get_steps(),
        }
    except Exception as exc:
        logger.exception("api_action_tap_at failed")
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/api/action/tap")
async def api_action_tap(body: dict):
    locator = body.get("locator", {})
    long_press = body.get("long_press", False)
    fallback_point = body.get("fallback_point")
    try:
        step, suggestions, page_ids = await _run_with_page_change(
            lambda: rec.do_tap(locator, long_press=long_press, fallback_point=fallback_point)
        )
        return {
            "success": True, "step": step.to_dict(), "steps": rec.get_steps(),
            "assert_suggestions": suggestions, "page_ids": page_ids,
        }
    except Exception as exc:
        logger.exception("api_action_tap failed")
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/api/action/input")
async def api_action_input(body: dict):
    text = body.get("text", "")
    step, suggestions, page_ids = await _run_with_page_change(lambda: rec.do_input(text))
    return {
        "success": True, "step": step.to_dict(), "steps": rec.get_steps(),
        "assert_suggestions": suggestions, "page_ids": page_ids,
    }


@app.post("/api/action/erase")
async def api_action_erase(body: dict = {}):
    chars = body.get("characters", 50)
    step = await asyncio.get_event_loop().run_in_executor(
        None, lambda: rec.do_erase(chars)
    )
    return {"success": True, "step": step.to_dict(), "steps": rec.get_steps()}


@app.post("/api/action/swipe")
async def api_action_swipe(body: dict):
    step, suggestions, page_ids = await _run_with_page_change(
        lambda: rec.do_swipe(
            direction=body.get("direction"),
            start=body.get("start"),
            end=body.get("end"),
            duration=body.get("duration", 500),
        )
    )
    return {
        "success": True, "step": step.to_dict(), "steps": rec.get_steps(),
        "assert_suggestions": suggestions, "page_ids": page_ids,
    }


@app.post("/api/action/scroll")
async def api_action_scroll(body: dict = {}):
    d = body.get("direction", "DOWN")
    step = await asyncio.get_event_loop().run_in_executor(
        None, lambda: rec.do_scroll(d)
    )
    return {"success": True, "step": step.to_dict(), "steps": rec.get_steps()}


@app.post("/api/action/back")
async def api_action_back():
    step, suggestions, page_ids = await _run_with_page_change(rec.do_back)
    return {
        "success": True, "step": step.to_dict(), "steps": rec.get_steps(),
        "assert_suggestions": suggestions, "page_ids": page_ids,
    }


@app.post("/api/action/launch")
async def api_action_launch(body: dict):
    app_id = body.get("app_id", default_app_id())
    step, suggestions, page_ids = await _run_with_page_change(lambda: rec.do_launch(app_id))
    return {
        "success": True, "step": step.to_dict(), "steps": rec.get_steps(),
        "assert_suggestions": suggestions, "page_ids": page_ids,
    }


@app.post("/api/action/stop")
async def api_action_stop(body: dict):
    app_id = body.get("app_id", default_app_id())
    step = await asyncio.get_event_loop().run_in_executor(
        None, lambda: rec.do_stop_app(app_id)
    )
    return {"success": True, "step": step.to_dict(), "steps": rec.get_steps()}


@app.post("/api/action/sleep")
async def api_action_sleep(body: dict):
    seconds = body.get("seconds", 5)
    step = rec.add_sleep(seconds)
    return {"success": True, "step": step.to_dict(), "steps": rec.get_steps()}


@app.post("/api/action/wait")
async def api_action_wait(body: dict):
    locator = body.get("locator", {})
    timeout = body.get("timeout", 10000)
    step = rec.add_wait(locator, timeout)
    return {"success": True, "step": step.to_dict(), "steps": rec.get_steps()}


@app.post("/api/action/assert_visible")
async def api_action_assert_visible(body: dict):
    locator = body.get("locator", {})
    step = rec.add_assert_visible(locator)
    return {"success": True, "step": step.to_dict(), "steps": rec.get_steps()}


@app.get("/api/action/suggestions")
async def api_action_suggestions():
    """轮询获取最近一次操作的断言建议（异步计算完成后返回）。"""
    if _pending_suggestions["ready"]:
        return {
            "ready": True,
            "assert_suggestions": _pending_suggestions["suggestions"],
            "page_ids": _pending_suggestions["page_ids"],
        }
    return {"ready": False, "assert_suggestions": [], "page_ids": []}


@app.get("/api/page_ids")
async def api_page_ids():
    """获取当前页面所有可见 ID，供手动插入断言使用。"""
    def _get():
        xml = rec.source()
        return rec.extract_page_ids(xml)
    try:
        ids = await asyncio.get_event_loop().run_in_executor(None, _get)
        return {"page_ids": ids}
    except Exception as e:
        return JSONResponse(status_code=502, content={"error": str(e)})


# ── Element picker ──────────────────────────────────────────

@app.post("/api/element/at")
async def api_element_at(body: dict):
    if not _session_state.get("ready"):
        return JSONResponse(
            status_code=503,
            content={
                "error": "session initializing",
                "found": False,
                "phase": _session_state.get("phase", "starting"),
            },
        )
    x_pct = body.get("x_pct", 50.0)
    y_pct = body.get("y_pct", 50.0)

    def _pick():
        return _pick_at_coords(x_pct, y_pct)

    try:
        result = await asyncio.get_event_loop().run_in_executor(None, _pick)
        elem = result.get("element") or {}
        strats = result.get("strategies", [])
        rec_strat = next((s for s in strats if s.get("recommended")), strats[0] if strats else {})
        logger.info(
            "element/at (%.0f%%,%.0f%%): found=%s type=%s name=%s → %s:%s",
            x_pct, y_pct, result.get("found"),
            elem.get("type", "?"), elem.get("name", "?"),
            rec_strat.get("type", "?"), rec_strat.get("value", "?"),
        )
        return result
    except Exception as e:
        logger.exception("element/at failed")
        return JSONResponse(status_code=502, content={"error": str(e), "found": False})


@app.get("/api/source")
async def api_source():
    try:
        xml = await asyncio.get_event_loop().run_in_executor(None, rec.source)
        return PlainTextResponse(xml)
    except Exception as e:
        return JSONResponse(status_code=502, content={"error": str(e)})


# ── Export ──────────────────────────────────────────────────

def _export_case_title(body: dict | None = None, *, query: str = "") -> str:
    """从 POST body 或 GET query 提取用例名称。"""
    if body:
        title = body.get("case_title") or body.get("case_name") or ""
        if title:
            return str(title).strip()
    return (query or "").strip()


def _resolve_case_file_path(path: str) -> Path | None:
    """校验并解析项目内用例文件路径。"""
    if not path or ".." in path:
        return None
    root = _project_root().resolve()
    full = (root / path).resolve()
    if not str(full).startswith(str(root)):
        return None
    if not full.is_file():
        return None
    if full.suffix.lower() not in (".py", ".yaml", ".yml"):
        return None
    return full


def _slug_from_export_path(path: str) -> str:
    """从保存路径推导用例 stem（用于 Python 函数名）。"""
    if not path:
        return ""
    return Path(path).stem


@app.get("/api/export/yaml")
async def api_export_yaml(case_title: str = ""):
    code = yaml_gen.generate(rec.steps, rec.app_id, case_title=case_title)
    return PlainTextResponse(code, media_type="text/yaml")


@app.get("/api/export/pycase")
async def api_export_pycase(case_title: str = "", case_slug: str = ""):
    code = pycase_gen.generate(
        rec.steps, rec.app_id, case_title=case_title, case_slug=case_slug,
    )
    return PlainTextResponse(code, media_type="text/x-python")


@app.post("/api/export/save")
async def api_export_save(body: dict):
    fmt = body.get("format", "yaml")
    path = body.get("path", "")
    case_title = _export_case_title(body)
    case_slug = _slug_from_export_path(path)

    if fmt == "yaml":
        code = yaml_gen.generate(rec.steps, rec.app_id, case_title=case_title)
        if not path:
            path = "flows/recorded/test_recorded.yaml"
    else:
        if not path:
            path = "pye2e/tests/recorded/test_recorded.py"
        case_slug = _slug_from_export_path(path)
        code = pycase_gen.generate(
            rec.steps, rec.app_id, case_title=case_title, case_slug=case_slug,
        )

    project_root = Path(__file__).parent.parent
    full_path = project_root / path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(code, encoding="utf-8")
    logger.info("Saved %s to %s", fmt, full_path)
    return {"success": True, "path": str(path), "lines": len(code.splitlines())}


# ── Test catalog & reports ────────────────────────────────────

@app.get("/api/test/catalog")
async def api_test_catalog(reports: int = Query(0)):
    """可运行的用例目录、文件与已有报告列表（带缓存）。"""
    return _get_test_catalog_cached(include_reports=bool(reports))


@app.get("/api/report/view/{slug}")
@app.get("/api/report/view/{slug}/{rest:path}")
async def api_report_view(slug: str, rest: str = "report.html"):
    """在录制控制台内直接打开用例 HTML 报告（含 flows 静态资源）。"""
    case_dir = _case_report_dir(slug)
    if case_dir is None:
        return JSONResponse(status_code=404, content={"error": f"Report not found: {slug}"})

    asset = rest.strip("/") if rest else "report.html"
    if not asset:
        asset = "report.html"
    target = (case_dir / asset).resolve()
    if not str(target).startswith(str(case_dir.resolve())):
        return JSONResponse(status_code=403, content={"error": "Invalid path"})

    if asset == "report.html":
        try:
            _ensure_pye2e_path()
            from lib.report_utils import rebuild_report_from_disk
            await asyncio.get_event_loop().run_in_executor(
                None, rebuild_report_from_disk, case_dir,
            )
        except Exception as exc:
            logger.warning("rebuild_report_from_disk(%s): %s", slug, exc)
        target = case_dir / "report.html"

    if not target.is_file():
        return JSONResponse(status_code=404, content={"error": f"Asset not found: {asset}"})

    media = "text/html" if target.suffix == ".html" else None
    return FileResponse(target, media_type=media)


# ── Run Test ──────────────────────────────────────────────────

@app.post("/api/export/run")
async def api_export_run(body: dict):
    """Save + run test, or run existing file (skip_save=true)."""
    global _test_proc, _test_log_path, _test_started_at

    if _test_proc and _test_proc.poll() is None:
        return JSONResponse({"error": "A test is already running", "pid": _test_proc.pid}, status_code=409)

    if rec.is_recording:
        return JSONResponse(
            status_code=400,
            content={
                "error": "请先暂停录制后再运行用例",
                "code": "recording_active",
                "is_recording": True,
            },
        )

    fmt = body.get("format", "pycase")
    path = body.get("path", "")
    skip_save = body.get("skip_save", False)
    run_dir = body.get("run_dir", False)
    case_title = _export_case_title(body)

    project_root = Path(__file__).parent.parent

    if skip_save:
        if not path:
            return JSONResponse({"error": "path is required when skip_save=true"}, status_code=400)
        full_path = project_root / path
        if run_dir or full_path.suffix == "":
            if not full_path.is_dir():
                return JSONResponse(
                    status_code=404,
                    content={"error": f"Directory not found: {path}"},
                )
        elif not full_path.is_file():
            return JSONResponse(status_code=404, content={"error": f"File not found: {path}"})
    else:
        if fmt == "yaml":
            code = yaml_gen.generate(rec.steps, rec.app_id, case_title=case_title)
            if not path:
                path = "flows/recorded/test_recorded.yaml"
        else:
            if not path:
                path = "pye2e/tests/recorded/test_recorded.py"
            case_slug = _slug_from_export_path(path)
            code = pycase_gen.generate(
                rec.steps, rec.app_id, case_title=case_title, case_slug=case_slug,
            )

        full_path = project_root / path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(code, encoding="utf-8")
        logger.info("Saved %s to %s (for run)", fmt, full_path)

    ts = time.strftime("%Y%m%d_%H%M%S")
    report_dir = project_root / "reports" / f"rec_{ts}"
    report_dir.mkdir(parents=True, exist_ok=True)
    log_path = report_dir / "recorder_run.log"
    _test_log_path = str(log_path)

    _stop_maestro_serve()

    run_script = project_root / "scripts" / "run_e2e.sh"
    run_args = ["bash", str(run_script)]
    if is_android():
        run_args.append("--platform=android")
    run_args.append(path)
    env = os.environ.copy()
    env["MAESTRO_PLATFORM"] = get_platform()
    if is_android():
        env["APP_ID"] = default_app_id()
    env.pop("VIRTUAL_ENV", None)

    log_file = open(log_path, "w")
    _test_proc = subprocess.Popen(
        run_args,
        cwd=str(project_root),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        env=env,
    )
    _test_started_at = time.time()
    logger.info("Started test: PID=%d, path=%s, log=%s", _test_proc.pid, path, _test_log_path)
    return {"success": True, "pid": _test_proc.pid, "path": path, "log": _test_log_path}


@app.get("/api/test/status")
async def api_test_status():
    """Check running test status and tail output."""
    if not _test_proc:
        return {"running": False, "message": "No test has been started"}

    running = _test_proc.poll() is None
    exit_code = _test_proc.returncode
    elapsed_sec = int(time.time() - _test_started_at) if running and _test_started_at else 0

    tail = ""
    tail_raw = ""
    log_lines_raw = 0
    log_lines_shown = 0
    log_stale_sec = 0.0
    failure_info: dict = {
        "failure_reason": "",
        "failure_hint": "",
        "failure_summary": "",
        "failure_details": [],
    }
    if _test_log_path and os.path.exists(_test_log_path):
        with open(_test_log_path, "r", errors="replace") as f:
            lines = f.readlines()
            tail_raw = "".join(lines[-280:])
            tail, log_lines_raw, log_lines_shown = _compact_test_log(tail_raw)
        if running:
            log_stale_sec = round(time.time() - os.path.getmtime(_test_log_path), 1)

    progress = _parse_test_progress(tail_raw, running)

    report_dir = ""
    report_info: dict = {"report_slug": "", "report_url": "", "has_report": False}
    parse_source = tail_raw or tail
    if not running and parse_source:
        report_info = _parse_test_report_info(parse_source)
        report_dir = report_info.get("report_dir", "")
        if exit_code not in (None, 0):
            failure_info = _analyze_failure(parse_source, exit_code)
    elif not running:
        failure_info = _analyze_failure(parse_source, exit_code)

    if _serve_was_stopped and not running:
        _schedule_serve_restart()

    serve_ready = False
    try:
        if requests.get(f"{_maestro_url.rstrip('/')}/health", timeout=2).ok:
            port = detect_wda_port()
            serve_ready = is_wda_ready(port) and not _serve_was_stopped
    except requests.RequestException:
        pass

    return {
        "running": running,
        "pid": _test_proc.pid,
        "exit_code": exit_code,
        "elapsed_sec": elapsed_sec,
        "log_stale_sec": log_stale_sec,
        "phase": progress.get("phase", ""),
        "phase_label": progress.get("phase_label", ""),
        "current_case": progress.get("current_case", ""),
        "last_line": progress.get("last_line", ""),
        "pytest_started": progress.get("pytest_started", False),
        "device_expected_offline": running,
        "tail": tail,
        "failure_reason": failure_info.get("failure_reason", ""),
        "failure_hint": failure_info.get("failure_hint", ""),
        "failure_summary": failure_info.get("failure_summary", ""),
        "failure_details": failure_info.get("failure_details", []),
        "log_lines_raw": log_lines_raw,
        "log_lines_shown": log_lines_shown,
        "log_filtered": log_lines_raw > log_lines_shown,
        "report_dir": report_dir,
        "report_slug": report_info.get("report_slug", ""),
        "report_url": report_info.get("report_url", ""),
        "has_report": report_info.get("has_report", False),
        "serve_restarting": _serve_restarting,
        "serve_ready": serve_ready and not _serve_was_stopped,
        "serve_needs_restart": _serve_was_stopped and not _serve_restarting and not running,
    }


@app.post("/api/serve/restart")
async def api_serve_restart():
    """Manually restart maestro-runner serve and reconnect recorder."""
    global _serve_was_stopped

    def _do_restart() -> bool:
        global _serve_was_stopped, _last_serve_restart_at
        with _serve_restart_lock:
            if time.time() - _last_serve_restart_at < 30:
                logger.info("Serve restart skipped (cooldown)")
                maestro_ok, wda_ok, _ = _connectivity_status()
                return maestro_ok and wda_ok
            _kill_serve_ports()
            time.sleep(2)
            ok = _start_maestro_serve()
            if ok:
                _serve_was_stopped = False
                _last_serve_restart_at = time.time()
            return ok

    try:
        ok = await asyncio.get_event_loop().run_in_executor(None, _do_restart)
        if ok:
            return {"success": True, "message": "maestro-runner serve restarted"}
        return JSONResponse(
            status_code=502,
            content={"success": False, "error": "maestro-runner serve failed to start"},
        )
    except Exception as exc:
        logger.exception("Manual serve restart failed")
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/api/test/stop")
async def api_test_stop():
    """Kill running test."""
    if not _test_proc or _test_proc.poll() is not None:
        return {"success": True, "message": "No running test"}
    _test_proc.terminate()
    logger.info("Terminated test PID=%d", _test_proc.pid)
    return {"success": True, "pid": _test_proc.pid}


# ── Main ────────────────────────────────────────────────────

def main():
    import uvicorn

    parser = argparse.ArgumentParser(description="Case Recorder Console")
    parser.add_argument("--port", type=int, default=3200)
    parser.add_argument("--maestro-url", default="http://localhost:9900")
    parser.add_argument("--wda-port", type=int, default=None,
                        help="WDA forwarded port (default: WDA_PORT env or auto-detect)")
    args = parser.parse_args()

    global _maestro_url, _wda_port
    _maestro_url = args.maestro_url
    _wda_port = args.wda_port or (int(os.environ["WDA_PORT"]) if os.environ.get("WDA_PORT") else None)

    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
