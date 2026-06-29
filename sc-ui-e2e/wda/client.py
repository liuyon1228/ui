"""WebDriverAgent HTTP client for external WDA (UIcase-style, port 8100 + iproxy)."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

_WDA_PORT_CANDIDATES = (8100, 8386, 8432, 8200, 8300, 8400, 8500)


def is_wda_ready(port: int, host: str = "localhost") -> bool:
    try:
        resp = requests.get(f"http://{host}:{port}/status", timeout=3)
        if not resp.ok:
            return False
        value = resp.json().get("value") or {}
        return bool(value.get("ready") or value.get("state") == "success")
    except requests.RequestException:
        return False


def detect_wda_port(default: int = 8100, host: str | None = None) -> int:
    host = host or os.environ.get("WDA_HOST", "localhost")
    env_port = os.environ.get("WDA_PORT")
    if env_port:
        return int(env_port)
    if is_wda_ready(default, host):
        return default
    for port in _WDA_PORT_CANDIDATES:
        if port != default and is_wda_ready(port, host):
            logger.info("Auto-detected WDA port: %d", port)
            return port
    return default


class WdaClient:
    """Low-level WDA session client."""

    def __init__(self, port: int | None = None, host: str | None = None, timeout: int = 45):
        self.host = host or os.environ.get("WDA_HOST", "localhost")
        self.port = port if port is not None else detect_wda_port()
        self.base = f"http://{self.host}:{self.port}"
        self.timeout = timeout
        self._session = requests.Session()
        self._sid: str = ""
        self._screen_size: tuple[int, int] | None = None

    def refresh_session(self) -> str:
        self._sid = ""
        return self.session_id

    @property
    def session_id(self) -> str:
        if not self._sid:
            try:
                resp = self._session.get(f"{self.base}/status", timeout=5)
                data = resp.json()
                self._sid = data.get("sessionId") or ""
                if not self._sid:
                    value = data.get("value") or {}
                    self._sid = value.get("sessionId") or ""
            except requests.RequestException as exc:
                logger.warning("WDA /status failed: %s", exc)
        return self._sid

    def create_session(self, app_id: str = "") -> str:
        """Create WDA session (required for Xcode-started external WDA)."""
        app_id = app_id or os.environ.get("APP_ID_IOS", "live.soulchill.ios")
        payload = {
            "capabilities": {
                "alwaysMatch": {
                    "bundleId": app_id,
                    "shouldWaitForQuiescence": False,
                }
            }
        }
        resp = self._session.post(
            f"{self.base}/session", json=payload, timeout=60,
        )
        resp.raise_for_status()
        body = resp.json()
        self._sid = body.get("sessionId") or ""
        if not self._sid and isinstance(body.get("value"), dict):
            self._sid = body["value"].get("sessionId", "")
        logger.info("WDA session created (app=%s, sid=%s)", app_id, self._sid[:12] if self._sid else "?")
        return self._sid

    def ensure_session(self, app_id: str = "") -> str:
        if self.session_id:
            return self._sid
        return self.create_session(app_id)

    def _url(self, path: str) -> str:
        sid = self.ensure_session()
        if not sid:
            raise RuntimeError("Failed to create WDA session")
        return f"{self.base}/session/{sid}{path}"

    def get(self, path: str, **kwargs) -> requests.Response:
        resp = self._session.get(self._url(path), timeout=kwargs.get("timeout", self.timeout))
        resp.raise_for_status()
        return resp

    def post(self, path: str, data: dict | None = None, **kwargs) -> requests.Response:
        resp = self._session.post(
            self._url(path), json=data or {},
            timeout=kwargs.get("timeout", self.timeout),
        )
        resp.raise_for_status()
        return resp

    def window_size(self) -> tuple[int, int]:
        if self._screen_size:
            return self._screen_size
        try:
            body = self.get("/window/size").json().get("value", {})
            w, h = int(body.get("width", 414)), int(body.get("height", 896))
            self._screen_size = (w, h)
            return self._screen_size
        except requests.RequestException:
            return (414, 896)

    def pct_to_px(self, point_str: str) -> tuple[int, int]:
        sw, sh = self.window_size()
        parts = point_str.replace("%", "").split(",")
        return int(sw * float(parts[0]) / 100), int(sh * float(parts[1]) / 100)

    def launch_app(self, app_id: str) -> None:
        self.post("/wda/apps/launch", {"bundleId": app_id})

    def stop_app(self, app_id: str) -> None:
        self.post("/wda/apps/terminate", {"bundleId": app_id})

    def tap(self, *, text: str | None = None, id: str | None = None,
            point: str | None = None, long_press: bool = False) -> None:
        if point:
            x, y = self.pct_to_px(point)
            payload: dict[str, Any] = {"x": x, "y": y}
            if long_press:
                payload["duration"] = 1.5
            self.post("/wda/tap", payload)
            return
        value = id or text
        if not value:
            raise ValueError("tap requires id, text, or point")
        resp = self.post("/elements", {"using": "name", "value": value})
        elems = resp.json().get("value", [])
        if not elems:
            raise RuntimeError(f"Element not found: {value}")
        eid = elems[0]["ELEMENT"]
        if long_press:
            self.post(f"/wda/element/{eid}/touchAndHold", {"duration": 1.5})
        else:
            self.post(f"/element/{eid}/click")

    def input_text(self, text: str) -> None:
        self.post("/wda/keys", {"value": list(text)})

    def erase_text(self, characters: int = 50) -> None:
        self.post("/wda/keys", {"value": ["\b"] * characters})

    def swipe(self, direction: str | None = None, start: str | None = None,
              end: str | None = None, duration: int = 500) -> None:
        if start and end:
            x1, y1 = self.pct_to_px(start)
            x2, y2 = self.pct_to_px(end)
            self.post("/wda/dragfromtoforduration", {
                "fromX": x1, "fromY": y1, "toX": x2, "toY": y2, "duration": duration / 1000,
            })
            return
        sw, sh = self.window_size()
        cx, cy = sw // 2, sh // 2
        deltas = {
            "UP": (0, sh // 3), "DOWN": (0, -sh // 3),
            "LEFT": (sw // 3, 0), "RIGHT": (-sw // 3, 0),
        }
        dx, dy = deltas.get((direction or "UP").upper(), (0, sh // 3))
        self.post("/wda/dragfromtoforduration", {
            "fromX": cx, "fromY": cy,
            "toX": cx + dx, "toY": cy + dy,
            "duration": duration / 1000,
        })

    def scroll(self, direction: str = "DOWN") -> None:
        self.swipe(direction=direction)

    def press_home(self) -> None:
        self.post("/wda/homescreen", {})

    def screenshot_raw(self) -> bytes:
        import base64
        body = self.get("/screenshot").json()
        return base64.b64decode(body.get("value", ""))

    def source_xml(self) -> str:
        return self.get("/source", timeout=45).json().get("value", "")

    def is_visible(self, text: str | None = None, id: str | None = None) -> bool:
        value = id or text
        if not value:
            return False
        try:
            resp = self.post("/elements", {"using": "name", "value": value})
            return bool(resp.json().get("value"))
        except requests.RequestException:
            return False

    def wait_for(self, text: str | None = None, id: str | None = None,
                 timeout_ms: int = 10000) -> bool:
        deadline = time.time() + timeout_ms / 1000
        while time.time() < deadline:
            if self.is_visible(text=text, id=id):
                return True
            time.sleep(0.5)
        return False

    def configure_mjpeg(self, framerate: int = 15, quality: int = 40, scale: int = 75) -> None:
        sid = self.session_id
        if not sid:
            return
        try:
            self._session.post(
                f"{self.base}/session/{sid}/appium/settings",
                json={"settings": {
                    "mjpegServerFramerate": framerate,
                    "mjpegServerScreenshotQuality": quality,
                    "mjpegScalingFactor": scale,
                }},
                timeout=5,
            )
        except requests.RequestException as exc:
            logger.warning("MJPEG config failed: %s", exc)
