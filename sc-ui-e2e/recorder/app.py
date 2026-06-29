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
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

import requests
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .recorder import Recorder, detect_wda_port, is_wda_ready
from .element_picker import pick_element_at
from .codegen.yaml_gen import YamlCodeGen
from .codegen.pycase_gen import PycaseCodeGen

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("recorder")

STATIC_DIR = Path(__file__).parent / "static"

rec: Recorder | None = None
_maestro_url = "http://localhost:9900"
_wda_port: int | None = None
_screen_cache: dict = {"b64": "", "ts": 0.0, "width": 0, "height": 0}
_source_cache: dict = {"xml": "", "ts": 0.0}
_SOURCE_CACHE_TTL = 10.0  # 秒
_source_prefetch_stop = threading.Event()
_ws_clients: set[WebSocket] = set()

yaml_gen = YamlCodeGen()
pycase_gen = PycaseCodeGen()

_test_proc: subprocess.Popen | None = None
_test_log_path: str | None = None
_serve_was_stopped = False
_serve_proc: subprocess.Popen | None = None
_serve_restarting = False
_serve_restart_lock = threading.Lock()


def _project_root() -> Path:
    return Path(__file__).parent.parent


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


EXTERNAL_WDA = os.environ.get("EXTERNAL_WDA", "1") == "1"


def _kill_serve_ports() -> None:
    """Free serve bridge port only — never kill external WDA (8100)."""
    for port in (9900, 3200):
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
            ["pkill", "-f", "serve_bridge"],
            capture_output=True, timeout=5, check=False,
        )
    except subprocess.SubprocessError as exc:
        logger.warning("Failed to pkill serve_bridge: %s", exc)


def _wait_serve_bridge_ready(timeout_s: int = 60) -> bool:
    """Wait until serve bridge AND external WDA are ready."""
    url = f"{_maestro_url.rstrip('/')}/health"
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            resp = requests.get(url, timeout=3)
            if resp.ok:
                port = detect_wda_port()
                if is_wda_ready(port):
                    return True
        except requests.RequestException:
            pass
        time.sleep(2)
    return False


def _reconnect_recorder_session() -> None:
    global rec
    if rec is None:
        return
    port = detect_wda_port()
    rec._wda_port = port
    rec._wda_base = f"http://localhost:{port}"
    rec._sid = ""
    _invalidate_source_cache()
    rec.ensure_session(rec.app_id or "live.soulchill.ios")
    rec.configure_mjpeg()
    logger.info("Recorder reconnected (wda=%d)", port)


def _start_maestro_serve() -> bool:
    """Start serve_bridge (external WDA mode) and reconnect recorder."""
    global _serve_proc, _serve_was_stopped

    root = _project_root()
    logs_dir = root / "logs"
    logs_dir.mkdir(exist_ok=True)
    log_path = logs_dir / "serve-bridge.log"

    port = detect_wda_port()
    if not is_wda_ready(port):
        logger.error("External WDA not ready on port %d", port)
        return False

    _kill_serve_ports()
    time.sleep(1)

    with open(log_path, "a", encoding="utf-8") as log_f:
        _serve_proc = subprocess.Popen(
            [sys.executable, "-m", "serve_bridge", "--port", "9900",
             "--output", "reports/recorder_session"],
            cwd=str(root),
            env=os.environ.copy(),
            stdout=log_f,
            stderr=subprocess.STDOUT,
        )
    logger.info("Starting serve_bridge (PID %d)", _serve_proc.pid)
    if not _wait_serve_bridge_ready():
        logger.error("serve_bridge failed to become ready")
        return False

    _serve_was_stopped = False
    _reconnect_recorder_session()
    logger.info("serve_bridge ready (external WDA port %d)", port)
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
    """External WDA mode: keep serve_bridge running during test runs."""
    logger.info("External WDA mode — serve_bridge kept alive for test run")


def _prefetch_source_loop() -> None:
    while not _source_prefetch_stop.wait(4):
        if rec is None:
            continue
        now = time.time()
        if now - _source_cache["ts"] < _SOURCE_CACHE_TTL * 0.7:
            continue
        try:
            xml = rec.source()
            if xml:
                _source_cache["xml"] = xml
                _source_cache["ts"] = time.time()
        except Exception as exc:
            logger.debug("Source prefetch skipped: %s", exc)


@asynccontextmanager
async def lifespan(application: FastAPI):
    global rec
    rec = Recorder(maestro_url=_maestro_url, wda_port=_wda_port)
    rec.ensure_session("live.soulchill.ios", force_launch=True)
    rec.configure_mjpeg()
    logger.info("Recorder backend started (maestro=%s, wda=%d)", _maestro_url, rec._wda_port)
    _source_prefetch_stop.clear()
    prefetch = threading.Thread(target=_prefetch_source_loop, daemon=True, name="source-prefetch")
    prefetch.start()
    yield
    _source_prefetch_stop.set()
    logger.info("Recorder backend shutting down")


app = FastAPI(title="Case Recorder", lifespan=lifespan)


# ── Static files ────────────────────────────────────────────

@app.get("/")
async def index():
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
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
    while True:
        try:
            raw = await loop.run_in_executor(None, rec.screenshot_raw)
            jpeg = await loop.run_in_executor(None, _png_to_jpeg, raw)
            yield (
                BOUNDARY
                + b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(jpeg)}\r\n".encode()
                + b"\r\n"
                + jpeg
                + b"\r\n"
            )
        except Exception as e:
            logger.warning("MJPEG fallback frame error: %s", e)
            await asyncio.sleep(1)
        await asyncio.sleep(0.02)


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
    """MJPEG 视频流。优先代理 WDA 原生 MJPEG（~10fps），不可用时回退到截图轮询。"""
    if _check_wda_mjpeg():
        logger.info("Using WDA native MJPEG stream (port 9100)")
        return StreamingResponse(
            _mjpeg_proxy_generator(),
            media_type="multipart/x-mixed-replace; boundary=--BoundaryString",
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
            await asyncio.sleep(0.3)
    finally:
        _ws_clients.discard(ws)
        logger.info("WebSocket client disconnected (%d remaining)", len(_ws_clients))


# ── Device info ─────────────────────────────────────────────

@app.get("/api/device")
async def api_device():
    try:
        info = await asyncio.get_event_loop().run_in_executor(None, rec.device_info)
        return info
    except Exception as e:
        return JSONResponse(status_code=502, content={"error": str(e)})


@app.get("/api/health")
async def api_health():
    try:
        h = await asyncio.get_event_loop().run_in_executor(None, rec.health)
        return {"status": "ok", "maestro": h}
    except Exception as e:
        return JSONResponse(status_code=502, content={"error": str(e)})


@app.get("/api/connection/health")
async def api_connection_health():
    """Full-stack connectivity check for frontend watchdog."""
    maestro_ok = False
    wda_ok = False
    wda_port = rec._wda_port if rec else detect_wda_port()
    try:
        maestro_ok = requests.get(
            f"{_maestro_url.rstrip('/')}/health", timeout=2,
        ).ok
    except requests.RequestException:
        pass
    wda_ok = is_wda_ready(wda_port)
    ok = maestro_ok and wda_ok and not _serve_was_stopped
    return {
        "ok": ok,
        "maestro": maestro_ok,
        "wda": wda_ok,
        "wda_port": wda_port,
        "serve_stopped": _serve_was_stopped,
        "serve_restarting": _serve_restarting,
        "test_running": bool(_test_proc and _test_proc.poll() is None),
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


# ── Actions (execute + record) ──────────────────────────────

def _invalidate_source_cache():
    _source_cache["ts"] = 0.0


def _get_cached_source() -> str:
    """获取当前的 source XML（优先用缓存）。"""
    now = time.time()
    if now - _source_cache["ts"] < _SOURCE_CACHE_TTL and _source_cache["xml"]:
        return _source_cache["xml"]
    try:
        xml = rec.source()
        _source_cache["xml"] = xml
        _source_cache["ts"] = now
        return xml
    except Exception:
        return ""


_pending_suggestions: dict = {"suggestions": [], "page_ids": [], "ready": True}


async def _run_with_page_change(action_fn) -> tuple:
    """执行操作并异步检测页面变化。返回 (step, suggestions, page_ids)。

    断言建议在后台计算，前端通过 /api/action/suggestions 轮询获取。
    """
    before_xml = _source_cache.get("xml", "")
    step = await asyncio.get_event_loop().run_in_executor(None, action_fn)
    _invalidate_source_cache()
    _pending_suggestions["ready"] = False

    async def _detect_async():
        def _detect():
            after_xml = rec._snapshot_source()
            _source_cache["xml"] = after_xml
            _source_cache["ts"] = time.time()
            suggestions = rec.detect_page_change(before_xml, after_xml)
            page_ids = rec.extract_page_ids(after_xml)
            return suggestions, page_ids
        suggestions, page_ids = await asyncio.get_event_loop().run_in_executor(None, _detect)
        _pending_suggestions["suggestions"] = suggestions
        _pending_suggestions["page_ids"] = page_ids
        _pending_suggestions["ready"] = True
        if suggestions:
            logger.info("Page change detected: %d new elements suggested", len(suggestions))

    asyncio.ensure_future(_detect_async())
    return step, [], []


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
    app_id = body.get("app_id", "live.soulchill.ios")
    step, suggestions, page_ids = await _run_with_page_change(lambda: rec.do_launch(app_id))
    return {
        "success": True, "step": step.to_dict(), "steps": rec.get_steps(),
        "assert_suggestions": suggestions, "page_ids": page_ids,
    }


@app.post("/api/action/stop")
async def api_action_stop(body: dict):
    app_id = body.get("app_id", "live.soulchill.ios")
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
    x_pct = body.get("x_pct", 50.0)
    y_pct = body.get("y_pct", 50.0)

    def _pick():
        now = time.time()
        if now - _source_cache["ts"] > _SOURCE_CACHE_TTL or not _source_cache["xml"]:
            _source_cache["xml"] = rec.source()
            _source_cache["ts"] = now
        xml = _source_cache["xml"]
        if rec._screen_size:
            w, h = rec._screen_size
        else:
            w, h = rec.window_size()
        return pick_element_at(xml, x_pct, y_pct, w, h)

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

@app.get("/api/export/yaml")
async def api_export_yaml():
    code = yaml_gen.generate(rec.steps, rec.app_id)
    return PlainTextResponse(code, media_type="text/yaml")


@app.get("/api/export/pycase")
async def api_export_pycase():
    code = pycase_gen.generate(rec.steps, rec.app_id)
    return PlainTextResponse(code, media_type="text/x-python")


@app.post("/api/export/save")
async def api_export_save(body: dict):
    fmt = body.get("format", "yaml")
    path = body.get("path", "")

    if fmt == "yaml":
        code = yaml_gen.generate(rec.steps, rec.app_id)
        if not path:
            path = "flows/recorded/test_recorded.yaml"
    else:
        code = pycase_gen.generate(rec.steps, rec.app_id)
        if not path:
            path = "pye2e/tests/recorded/test_recorded.py"

    project_root = Path(__file__).parent.parent
    full_path = project_root / path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(code, encoding="utf-8")
    logger.info("Saved %s to %s", fmt, full_path)
    return {"success": True, "path": str(path), "lines": len(code.splitlines())}


# ── Run Test ──────────────────────────────────────────────────

@app.post("/api/export/run")
async def api_export_run(body: dict):
    """Save + run test, or run existing file (skip_save=true)."""
    global _test_proc, _test_log_path

    if _test_proc and _test_proc.poll() is None:
        return JSONResponse({"error": "A test is already running", "pid": _test_proc.pid}, status_code=409)

    fmt = body.get("format", "pycase")
    path = body.get("path", "")
    skip_save = body.get("skip_save", False)

    project_root = Path(__file__).parent.parent

    if skip_save:
        if not path:
            return JSONResponse({"error": "path is required when skip_save=true"}, status_code=400)
        full_path = project_root / path
        if not full_path.exists():
            return JSONResponse({"error": f"File not found: {path}"}, status_code=404)
    else:
        if fmt == "yaml":
            code = yaml_gen.generate(rec.steps, rec.app_id)
            if not path:
                path = "flows/recorded/test_recorded.yaml"
        else:
            code = pycase_gen.generate(rec.steps, rec.app_id)
            if not path:
                path = "pye2e/tests/recorded/test_recorded.py"

        full_path = project_root / path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(code, encoding="utf-8")
        logger.info("Saved %s to %s (for run)", fmt, full_path)

    ts = time.strftime("%Y%m%d_%H%M%S")
    report_dir = project_root / "reports" / f"rec_{ts}"
    report_dir.mkdir(parents=True, exist_ok=True)
    log_path = report_dir / "recorder_run.log"
    _test_log_path = str(log_path)

    # External WDA: serve_bridge stays up — no need to kill before run_e2e.sh

    run_script = project_root / "scripts" / "run_e2e.sh"
    env = os.environ.copy()
    env.pop("VIRTUAL_ENV", None)

    log_file = open(log_path, "w")
    _test_proc = subprocess.Popen(
        ["bash", str(run_script), path],
        cwd=str(project_root),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        env=env,
    )
    logger.info("Started test: PID=%d, path=%s, log=%s", _test_proc.pid, path, _test_log_path)
    return {"success": True, "pid": _test_proc.pid, "path": path, "log": _test_log_path}


@app.get("/api/test/status")
async def api_test_status():
    """Check running test status and tail output."""
    if not _test_proc:
        return {"running": False, "message": "No test has been started"}

    running = _test_proc.poll() is None
    exit_code = _test_proc.returncode

    tail = ""
    if _test_log_path and os.path.exists(_test_log_path):
        with open(_test_log_path, "r", errors="replace") as f:
            lines = f.readlines()
            tail = "".join(lines[-50:])

    report_dir = ""
    if not running and tail:
        for line in tail.splitlines():
            if "Report:" in line or "Generated at:" in line:
                report_dir = line.split(":", 1)[-1].strip() if ":" in line else ""
                break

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
        "tail": tail,
        "report_dir": report_dir,
        "serve_restarting": _serve_restarting,
        "serve_ready": serve_ready and not _serve_was_stopped,
        "serve_needs_restart": _serve_was_stopped and not _serve_restarting and not running,
    }


@app.post("/api/serve/restart")
async def api_serve_restart():
    """Manually restart maestro-runner serve and reconnect recorder."""
    global _serve_was_stopped

    def _do_restart() -> bool:
        global _serve_was_stopped
        with _serve_restart_lock:
            _kill_serve_ports()
            time.sleep(1)
            _serve_was_stopped = True
            return _start_maestro_serve()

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
