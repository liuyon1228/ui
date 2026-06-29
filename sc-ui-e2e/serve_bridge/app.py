"""Maestro-compatible HTTP bridge over external WDA.

Replaces maestro-runner serve when using UIcase-style external WDA (Xcode + iproxy).
Python pytest and Recorder Run use this on port 9900 without starting a second WDA.
"""

from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse, PlainTextResponse, Response

# Allow imports from project root
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from wda.client import WdaClient, is_wda_ready, detect_wda_port

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("serve_bridge")

app = FastAPI(title="WDA Serve Bridge")
_wda: WdaClient | None = None
_report_dir: str = ""


def _client() -> WdaClient:
    global _wda
    if _wda is None:
        _wda = WdaClient()
    return _wda


@app.get("/health")
def health():
    port = detect_wda_port()
    ok = is_wda_ready(port)
    return {
        "status": "ok" if ok else "degraded",
        "platform": "ios",
        "device": os.environ.get("DEVICE_NAME", "iPhone"),
        "wda_port": port,
        "wda_ready": ok,
        "mode": "external_wda",
    }


@app.get("/device")
def device():
    c = _client()
    w, h = c.window_size()
    return {
        "platform": "ios",
        "screenWidth": w,
        "screenHeight": h,
        "windowWidth": w,
        "windowHeight": h,
        "deviceName": os.environ.get("DEVICE_NAME", "iPhone"),
        "isSimulator": False,
    }


@app.post("/tap")
def tap(body: dict):
    c = _client()
    try:
        c.tap(
            text=body.get("text"), id=body.get("id"),
            point=body.get("point"), long_press=body.get("longPress", False),
        )
        return {"success": True}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/input")
def input_text(body: dict):
    try:
        _client().input_text(body.get("text", ""))
        return {"success": True}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/erase")
def erase(body: dict):
    try:
        _client().erase_text(body.get("characters", 50))
        return {"success": True}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/swipe")
def swipe(body: dict):
    try:
        _client().swipe(
            direction=body.get("direction"),
            start=body.get("start"), end=body.get("end"),
            duration=body.get("duration", 500),
        )
        return {"success": True}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/scroll")
def scroll(body: dict):
    try:
        _client().scroll(body.get("direction", "DOWN"))
        return {"success": True}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/back")
def back():
    try:
        _client().press_home()
        return {"success": True}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/press_key")
def press_key(body: dict):
    return {"success": True, "message": f"key {body.get('key')} not implemented on external WDA"}


@app.post("/launch")
def launch(body: dict):
    try:
        _client().launch_app(body.get("appId", "live.soulchill.ios"))
        return {"success": True}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/stop")
def stop_app(body: dict):
    try:
        _client().stop_app(body.get("appId", "live.soulchill.ios"))
        return {"success": True}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.post("/visible")
def visible(body: dict):
    ok = _client().is_visible(text=body.get("text"), id=body.get("id"))
    return {"success": True, "visible": ok}


@app.post("/wait")
def wait_elem(body: dict):
    ok = _client().wait_for(
        text=body.get("text"), id=body.get("id"),
        timeout_ms=body.get("timeout", 10000),
    )
    if ok:
        return {"success": True}
    return {"success": False, "error": "timeout"}


@app.get("/screenshot")
def screenshot(raw: bool = Query(default=False)):
    try:
        png = _client().screenshot_raw()
        if raw:
            return Response(content=png, media_type="image/png")
        import base64
        return {"success": True, "value": base64.b64encode(png).decode("ascii")}
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


@app.get("/source")
def source():
    try:
        return PlainTextResponse(_client().source_xml())
    except Exception as exc:
        return JSONResponse(status_code=502, content={"success": False, "error": str(exc)})


# ── Report stubs (pytest hooks) ──────────────────────────────

@app.post("/report/start")
def report_start(body: dict):
    return {"success": True, "name": body.get("name", "")}


@app.post("/report/end")
def report_end(body: dict):
    return {"success": True, "status": body.get("status", "passed")}


@app.post("/report/screenshot")
def report_screenshot(body: dict):
    return {"success": True}


@app.post("/report/generate")
def report_generate():
    return {"success": True, "report_dir": _report_dir}


# ── YAML flow (optional hybrid via maestro-runner binary) ────

@app.post("/run_flow")
def run_flow(body: dict):
    path = body.get("path", "")
    if not path:
        return JSONResponse(status_code=400, content={"success": False, "error": "path required"})
    maestro = _ROOT / "bin" / "maestro-runner"
    if not maestro.exists():
        return JSONResponse(status_code=501, content={
            "success": False,
            "error": "YAML run_flow requires HYBRID mode — set ENABLE_MAESTRO_YAML=1 and use external WDA separately",
        })
    if os.environ.get("ENABLE_MAESTRO_YAML") != "1":
        return JSONResponse(status_code=501, content={
            "success": False,
            "error": "YAML flows disabled in external-WDA mode. Use Python tests (pye2e/) or set ENABLE_MAESTRO_YAML=1",
        })
    full = _ROOT / path
    env = {**os.environ, **(body.get("env") or {})}
    proc = subprocess.run(
        [str(maestro), "--platform", "ios", "test", str(full)],
        cwd=str(_ROOT), env=env, capture_output=True, text=True,
    )
    return {
        "success": proc.returncode == 0,
        "exit_code": proc.returncode,
        "stdout": proc.stdout[-2000:] if proc.stdout else "",
        "stderr": proc.stderr[-2000:] if proc.stderr else "",
    }


@app.post("/run_yaml")
def run_yaml(body: dict):
    return JSONResponse(status_code=501, content={
        "success": False, "error": "run_yaml not supported in external-WDA mode",
    })


def main():
    parser = argparse.ArgumentParser(description="WDA Serve Bridge (maestro-compatible)")
    parser.add_argument("--port", type=int, default=9900)
    parser.add_argument("--output", default="reports/serve_session")
    args = parser.parse_args()
    global _report_dir
    _report_dir = str((_ROOT / args.output).resolve())
    os.makedirs(_report_dir, exist_ok=True)

    port = detect_wda_port()
    if not is_wda_ready(port):
        logger.error("WDA not ready on port %d — start WDA in Xcode + iproxy first", port)
        sys.exit(1)
    logger.info("WDA ready on port %d, creating session...", port)
    client = WdaClient(port=port)
    app_id = os.environ.get("APP_ID_IOS", "live.soulchill.ios")
    client.ensure_session(app_id)
    global _wda
    _wda = client
    logger.info("Starting serve bridge on :%d", args.port)

    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
