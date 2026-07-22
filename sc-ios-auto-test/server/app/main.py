from __future__ import annotations
import asyncio
import base64
import os
import logging

import httpx
from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse

from .xml_parser import parse_wda_xml
from .ocr_service import ocr_from_screenshot, find_text_position, warmup_ocr

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DEFAULT_WDA_PORT = "8432"
WDA_TIMEOUT = 10.0
SERVE_TIMEOUT = 15.0

app = FastAPI(title="UI Server (Python)")


def _platform() -> str:
    return os.environ.get("MAESTRO_PLATFORM", "ios").strip().lower()


def _serve_url() -> str:
    return os.environ.get("MAESTRO_SERVE_URL", "http://localhost:9900").rstrip("/")


@app.on_event("startup")
async def _startup():
    logger.info("Warming up OCR model...")
    warmup_ocr()
    logger.info("OCR model ready (platform=%s)", _platform())


async def _fetch_wda_source(wda_port: str) -> str:
    url = f"http://localhost:{wda_port}/source"
    async with httpx.AsyncClient(timeout=WDA_TIMEOUT) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        body = resp.json()
        return body.get("value", "")


async def _fetch_serve_source() -> str:
    url = f"{_serve_url()}/source"
    async with httpx.AsyncClient(timeout=SERVE_TIMEOUT) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.text


async def _fetch_ui_source(wda_port: str) -> str:
    if _platform() == "android":
        return await _fetch_serve_source()
    return await _fetch_wda_source(wda_port)


async def _fetch_wda_screenshot(wda_port: str) -> str:
    """Fetch screenshot from WDA, return base64-encoded PNG string."""
    url = f"http://localhost:{wda_port}/screenshot"
    async with httpx.AsyncClient(timeout=WDA_TIMEOUT) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        body = resp.json()
        return body.get("value", "")


async def _fetch_serve_screenshot_b64() -> str:
    url = f"{_serve_url()}/screenshot?raw=true"
    async with httpx.AsyncClient(timeout=SERVE_TIMEOUT) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return base64.b64encode(resp.content).decode("ascii")


async def _fetch_ui_screenshot_b64(wda_port: str) -> str:
    if _platform() == "android":
        return await _fetch_serve_screenshot_b64()
    return await _fetch_wda_screenshot(wda_port)


async def _fetch_wda_window_size(wda_port: str) -> dict:
    """Get WDA window size (logical points)."""
    url = f"http://localhost:{wda_port}/window/size"
    async with httpx.AsyncClient(timeout=WDA_TIMEOUT) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        body = resp.json()
        return body.get("value", {})


@app.get("/health")
async def health():
    port = int(os.environ.get("UI_SERVER_PORT", "3100"))
    return {"status": "ok", "port": port, "platform": _platform()}


@app.get("/check")
async def check(wdaPort: str = Query(default=DEFAULT_WDA_PORT)):
    try:
        xml = await _fetch_ui_source(wdaPort)
        result = parse_wda_xml(xml)
        return result
    except Exception as e:
        return JSONResponse(
            status_code=502,
            content={"error": str(e), "page": "unknown", "popups": ""},
        )


@app.get("/elements")
async def elements(wdaPort: str = Query(default=DEFAULT_WDA_PORT)):
    try:
        xml = await _fetch_ui_source(wdaPort)
        result = parse_wda_xml(xml)
        return {"elements": result["elements"], "total": len(result["elements"])}
    except Exception as e:
        return JSONResponse(
            status_code=502,
            content={"error": str(e), "elements": []},
        )


@app.get("/ocr")
async def ocr(
    wdaPort: str = Query(default=DEFAULT_WDA_PORT),
    text: str = Query(default=""),
):
    """Take device screenshot → OCR → find target text → return position."""
    try:
        screenshot_b64 = await _fetch_ui_screenshot_b64(wdaPort)
        if not screenshot_b64:
            return JSONResponse(
                status_code=502,
                content={"error": "Empty screenshot", "found": False},
            )

        wda_w = 0
        wda_h = 0
        if _platform() != "android":
            win_size = await _fetch_wda_window_size(wdaPort)
            wda_w = win_size.get("width", 0)
            wda_h = win_size.get("height", 0)

        loop = asyncio.get_event_loop()
        items = await loop.run_in_executor(None, ocr_from_screenshot, screenshot_b64)

        if wda_w and wda_h and items:
            img_w = items[0].get("img_width", 1)
            img_h = items[0].get("img_height", 1)
            scale_x = wda_w / img_w
            scale_y = wda_h / img_h
            logger.info("Pixel→WDA scale: %.3f x %.3f (img=%dx%d wda=%dx%d)",
                        scale_x, scale_y, img_w, img_h, wda_w, wda_h)
            for item in items:
                item["center_x"] = round(item["center_x"] * scale_x)
                item["center_y"] = round(item["center_y"] * scale_y)

        logger.info("OCR found %d items: %s", len(items), [it["text"] for it in items])

        if text:
            position = find_text_position(items, text)
            logger.info("OCR search '%s' → %s", text, position)
            return position

        return {"items": items, "total": len(items)}
    except Exception as e:
        logger.exception("OCR failed")
        return JSONResponse(
            status_code=502,
            content={"error": str(e), "found": False},
        )
