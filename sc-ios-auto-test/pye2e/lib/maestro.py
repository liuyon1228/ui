"""
maestro-runner serve 模式的 Python 客户端。

用法:
    from lib.maestro import Maestro

    m = Maestro("http://localhost:9900")
    m.launch_app("live.soulchill.ios")
    m.wait_for("SoulChill", timeout=15000)
    m.tap(id="login_phone_button")

    # UI 解析（直接调用，不走 HTTP Server）
    ui = m.check_ui()
    print(ui["page"]["name"])

    # OCR 文字查找（直接调用，不走 HTTP Server）
    result = m.ocr_find("登录")
    if result["found"]:
        m.tap(point=result["point"])
"""

import logging
import os
from typing import Optional

import requests

logger = logging.getLogger(__name__)


class MaestroError(Exception):
    """maestro-runner 操作失败时抛出的异常。"""
    pass


class _SourceCache:
    """缓存 WDA /source XML，短时间内复用避免重复请求。"""

    def __init__(self, ttl: float = 1.5):
        self._ttl = ttl
        self._xml: str = ""
        self._ts: float = 0.0
        self._parsed: dict | None = None

    def get_xml(self, fetcher) -> str:
        import time
        now = time.time()
        if now - self._ts < self._ttl and self._xml:
            return self._xml
        self._xml = fetcher()
        self._ts = now
        self._parsed = None
        return self._xml

    def get_parsed(self, fetcher, parser) -> dict:
        xml = self.get_xml(fetcher)
        if self._parsed is None:
            self._parsed = parser(xml)
        return self._parsed

    def invalidate(self):
        self._ts = 0.0
        self._parsed = None


class Maestro:
    """maestro-runner serve 模式的 Python SDK。"""

    _DISMISSABLE_PATHS = frozenset({"/tap", "/swipe", "/input", "/erase", "/wait", "/visible"})
    _MAX_DISMISS_RETRIES = 3

    def __init__(self, url: str = "http://localhost:9900", timeout: int = 120):
        self.url = url.rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()
        self._dismissing = False
        self._source_cache = _SourceCache(ttl=1.5)

    # --- Health & Info ---

    def health(self) -> dict:
        return self._get("/health")

    def device_info(self) -> dict:
        return self._get("/device")

    # --- Tap ---

    def _step_shot(self, action: str) -> None:
        try:
            from .case_capture import capture_step_screenshot
            capture_step_screenshot(self, action)
        except Exception as exc:
            logger.debug("Step screenshot skipped: %s", exc)

    def tap(self, text: str = None, *, id: str = None, point: str = None,
            index: str = None, long_press: bool = False, optional: bool = False) -> dict:
        result = self._post("/tap", {
            "text": text, "id": id, "point": point,
            "index": index, "longPress": long_press, "optional": optional,
        })
        self._source_cache.invalidate()
        target = id or point or text or "tap"
        self._step_shot(f"tap_{target}")
        return result

    def long_press(self, text: str = None, *, id: str = None, point: str = None) -> dict:
        return self.tap(text, id=id, point=point, long_press=True)

    # --- Input ---

    def input_text(self, text: str) -> dict:
        result = self._post("/input", {"text": text})
        self._source_cache.invalidate()
        return result

    def erase_text(self, characters: int = 50) -> dict:
        result = self._post("/erase", {"characters": characters})
        self._source_cache.invalidate()
        return result

    # --- Gestures ---

    def swipe(self, direction: str = None, *, start: str = None,
              end: str = None, duration: int = 500) -> dict:
        result = self._post("/swipe", {
            "direction": direction, "start": start,
            "end": end, "duration": duration,
        })
        self._source_cache.invalidate()
        return result

    def scroll(self, direction: str = "DOWN") -> dict:
        result = self._post("/scroll", {"direction": direction})
        self._source_cache.invalidate()
        return result

    def back(self) -> dict:
        result = self._post("/back", {})
        self._source_cache.invalidate()
        return result

    def press_key(self, key: str) -> dict:
        return self._post("/press_key", {"key": key})

    # --- App lifecycle ---

    def launch_app(self, app_id: str) -> dict:
        return self._post("/launch", {"appId": app_id})

    def stop_app(self, app_id: str) -> dict:
        return self._post("/stop", {"appId": app_id})

    # --- Visibility ---

    def is_visible(self, text: str = None, *, id: str = None,
                   timeout: int = 0) -> bool:
        r = self._post("/visible", {"text": text, "id": id, "timeout": timeout})
        return r.get("visible", False)

    def assert_visible(self, text: str = None, *, id: str = None):
        if not self.is_visible(text, id=id):
            raise AssertionError(f"Expected visible: text={text} id={id}")
        target = id or text or "visible"
        self._step_shot(f"assertVisible_{target}")

    def assert_not_visible(self, text: str = None, *, id: str = None):
        if self.is_visible(text, id=id):
            raise AssertionError(f"Expected not visible: text={text} id={id}")
        target = id or text or "not_visible"
        self._step_shot(f"assertNotVisible_{target}")

    # --- Wait ---

    def wait_for(self, text: str = None, *, id: str = None,
                 timeout: int = 10000) -> dict:
        r = self._post("/wait", {"text": text, "id": id, "timeout": timeout})
        if not r.get("success"):
            raise MaestroError(
                f"wait_for timed out: text={text} id={id} "
                f"error={r.get('error', r.get('message', ''))}"
            )
        return r

    # --- Screenshot ---

    def screenshot(self, save_to: str = None) -> dict:
        if save_to:
            png = self.screenshot_raw()
            os.makedirs(os.path.dirname(save_to) or ".", exist_ok=True)
            with open(save_to, "wb") as f:
                f.write(png)
            return {"success": True, "path": save_to, "size": len(png)}
        return self._get("/screenshot")

    def screenshot_raw(self) -> bytes:
        """获取截图的原始 PNG 字节，跳过 base64 编解码。"""
        resp = self._session.get(
            f"{self.url}/screenshot?raw=true", timeout=self.timeout
        )
        resp.raise_for_status()
        return resp.content

    # --- Source ---

    def _fetch_raw_source(self) -> str:
        """直接从 maestro-runner 获取 WDA XML（不走缓存）。"""
        import time as _time
        for attempt in range(3):
            try:
                resp = self._session.get(f"{self.url}/source", timeout=self.timeout)
                resp.raise_for_status()
                return resp.text
            except Exception:
                if attempt == 2:
                    raise
                logger.warning("_fetch_raw_source attempt %d failed, retrying...", attempt + 1)
                _time.sleep(2)

    def source(self, retries: int = 3) -> str:
        """获取 UI 层级原始 XML（有短时缓存）。

        maestro-runner /source 直接返回 WDA XML 字符串（非 JSON）。
        """
        return self._source_cache.get_xml(self._fetch_raw_source)

    # --- UI Parse & OCR (local, no HTTP Server needed) ---

    def check_ui(self) -> dict:
        """获取 WDA UI 层级并解析为结构化页面/弹窗信息（有短时缓存）。

        Returns:
            {"page": {"name": "home", ...}, "popups": {"list": ..., ...}, ...}
        """
        from .ui_parser import check_ui as _parse
        try:
            return self._source_cache.get_parsed(self._fetch_raw_source, _parse)
        except Exception:
            logger.warning("check_ui: source() failed, returning unknown")
            return {"page": {"name": "unknown"}, "popups": {"list": ""}, "srcLen": 0, "elements": []}

    def ocr_find(self, text: str, region=None) -> dict:
        """截图 + OCR 查找指定文字，返回坐标信息。

        使用 raw PNG 字节获取截图（跳过 base64 编解码），用本地 PaddleOCR 识别。

        Args:
            text: 要查找的文字。
            region: Optional (top%, left%, bottom%, right%) to crop before OCR.
                    e.g. (70, 0, 100, 100) = only scan bottom 30% of the screen.

        Returns:
            {"found": True, "text": "登录", "point": "50%,90%", ...}
        """
        from .ocr import ocr_find as _find
        png = self.screenshot_raw()
        if not png:
            logger.warning("Empty screenshot from maestro-runner")
            return {"found": False, "text": text, "point": ""}
        return _find(png, text, region=region)

    def ocr_all(self) -> list[dict]:
        """截图 + OCR 识别所有文字。

        Returns:
            [{"text": "登录", "center_x_pct": 50.0, "center_y_pct": 90.0, ...}, ...]
        """
        from .ocr import ocr_all as _all
        png = self.screenshot_raw()
        if not png:
            return []
        return _all(png)

    # --- Run YAML / Flow ---

    def run_yaml(self, yaml_content: str, env: dict = None) -> dict:
        return self._post("/run_yaml", {"yaml": yaml_content, "env": env or {}})

    def run_flow(self, path: str, env: dict = None) -> dict:
        return self._post("/run_flow", {"path": path, "env": env or {}})

    # --- Report ---

    def report_start(self, name: str) -> dict:
        return self._post("/report/start", {"name": name})

    def report_end(self, status: str = "passed") -> dict:
        return self._post("/report/end", {"status": status})

    def report_screenshot(self, label: str = "screenshot", status: str = "passed") -> dict:
        return self._post("/report/screenshot", {"label": label, "status": status})

    def report_generate(self) -> dict:
        return self._post("/report/generate", {})

    # --- Popup auto-dismiss ---

    def _dismiss_one_popup(self) -> bool:
        """检测并关闭一个弹窗（委托给 PopupHandler）。"""
        from .popup_handler import PopupHandler
        self._dismissing = True
        try:
            return PopupHandler(self).dismiss_one()
        finally:
            self._dismissing = False

    # --- HTTP helpers ---

    def _get(self, path: str, retries: int = 3) -> dict:
        import time as _time
        for attempt in range(retries):
            try:
                resp = self._session.get(f"{self.url}{path}", timeout=self.timeout)
                resp.raise_for_status()
                return resp.json()
            except Exception:
                if attempt == retries - 1:
                    raise
                logger.warning("_get(%s) attempt %d failed, retrying...", path, attempt + 1)
                _time.sleep(2)

    def _post(self, path: str, data: dict, retries: int = 2) -> dict:
        import time as _time
        cleaned = {k: v for k, v in data.items() if v is not None}
        for attempt in range(retries):
            try:
                resp = self._session.post(
                    f"{self.url}{path}", json=cleaned, timeout=self.timeout
                )
                resp.raise_for_status()
                result = resp.json()
                if not result.get("success", True) and not cleaned.get("optional"):
                    if path in self._DISMISSABLE_PATHS and not self._dismissing:
                        for dismiss_attempt in range(self._MAX_DISMISS_RETRIES):
                            if not self._dismiss_one_popup():
                                break
                            logger.info("popup dismissed, retrying %s (attempt %d/%d)",
                                        path, dismiss_attempt + 1, self._MAX_DISMISS_RETRIES)
                            _time.sleep(0.5)
                            resp = self._session.post(
                                f"{self.url}{path}", json=cleaned, timeout=self.timeout
                            )
                            resp.raise_for_status()
                            result = resp.json()
                            if result.get("success", True):
                                return result
                    error_msg = result.get("error") or result.get("message") or "unknown error"
                    raise MaestroError(f"{path} failed: {error_msg}")
                return result
            except MaestroError:
                raise
            except Exception:
                if attempt == retries - 1:
                    raise
                logger.warning("_post(%s) attempt %d failed, retrying...", path, attempt + 1)
                _time.sleep(2)
