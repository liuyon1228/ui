"""Case 录制核心引擎 — 管理录制状态、执行操作并记录步骤。

通过 maestro-runner serve HTTP API 执行真实操作，同时维护有序的步骤列表。
配合 element_picker 实现坐标反向元素定位，配合 codegen 实现代码导出。
"""

from __future__ import annotations

import base64
import logging
import os
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Optional

import requests

logger = logging.getLogger(__name__)

_WDA_PORT_CANDIDATES = (8432, 8386, 8100, 8200, 8300, 8400, 8500)


def is_wda_ready(port: int) -> bool:
    """Check whether WDA on the given local forwarded port accepts commands."""
    try:
        resp = requests.get(f"http://localhost:{port}/status", timeout=2)
        if not resp.ok:
            return False
        value = resp.json().get("value") or {}
        return bool(value.get("ready") or value.get("state") == "success")
    except requests.RequestException:
        return False


def _wda_port_ready(port: int) -> bool:
    return is_wda_ready(port)


def detect_wda_port(default: int = 8432) -> int:
    """Resolve WDA port: not env WDA_PORT, then probe common forwarded ports."""
    env_port = os.environ.get("WDA_PORT")
    if env_port:
        return int(env_port)
    if _wda_port_ready(default):
        return default
    for port in _WDA_PORT_CANDIDATES:
        if port != default and _wda_port_ready(port):
            logger.info("Auto-detected WDA port: %d", port)
            return port
    return default

# 页面变化检测用的关键 element types
_KEY_ELEM_TYPES = {
    "XCUIElementTypeButton",
    "XCUIElementTypeStaticText",
    "XCUIElementTypeTextField",
    "XCUIElementTypeSecureTextField",
    "XCUIElementTypeSearchField",
    "XCUIElementTypeSwitch",
    "XCUIElementTypeImage",
    "XCUIElementTypeLink",
    "XCUIElementTypeNavigationBar",
    "XCUIElementTypeTabBar",
    "XCUIElementTypeCell",
}


@dataclass
class RecordedStep:
    """一条录制步骤。"""
    action: str              # tap / input / swipe / back / launch / stop / wait / assert / erase
    locator: dict            # {"id": "xxx"} / {"text": "xxx"} / {"point": "50%,50%"} / {}
    params: dict = field(default_factory=dict)   # 额外参数
    timestamp: float = 0.0
    screenshot_b64: str = ""

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "locator": self.locator,
            "params": self.params,
            "timestamp": self.timestamp,
            "has_screenshot": bool(self.screenshot_b64),
        }


class Recorder:
    """Case 录制器。优先直连 WDA（低延迟），maestro-runner 仅用于初始化和降级。"""

    def __init__(self, maestro_url: str = "http://localhost:9900",
                 wda_port: int | None = None, timeout: int = 30):
        self.maestro_url = maestro_url.rstrip("/")
        resolved = wda_port if wda_port is not None else detect_wda_port()
        self._wda_port = resolved
        self._wda_base = f"http://localhost:{resolved}"
        logger.info("WDA direct port: %d", resolved)
        self.timeout = timeout
        self._session = requests.Session()
        self.steps: list[RecordedStep] = []
        self.is_recording: bool = False
        self.app_id: str = ""
        self._sid: str = ""
        self._screen_size: tuple[int, int] | None = None

    @property
    def _wda_sid(self) -> str:
        """获取 WDA session ID（缓存 + 自动刷新 + 无 session 时自动创建）。"""
        if not self._sid:
            self._sid = self._get_wda_session_id(self._wda_port)
        if not self._sid:
            self._sid = self._create_wda_session()
        return self._sid

    def _create_wda_session(self, app_id: str = "") -> str:
        """为 Xcode 启动的外部 WDA 创建 session。"""
        aid = app_id or self.app_id or "live.soulchill.ios"
        payload = {
            "capabilities": {
                "alwaysMatch": {
                    "bundleId": aid,
                    "shouldWaitForQuiescence": False,
                }
            }
        }
        resp = self._session.post(
            f"{self._wda_base}/session", json=payload, timeout=60,
        )
        resp.raise_for_status()
        body = resp.json()
        sid = body.get("sessionId") or ""
        if not sid and isinstance(body.get("value"), dict):
            sid = body["value"].get("sessionId", "")
        logger.info("WDA session created (app=%s, sid=%s)", aid, sid[:12] if sid else "?")
        return sid

    def _wda_url(self, path: str) -> str:
        return f"{self._wda_base}/session/{self._wda_sid}{path}"

    def _wda_get(self, path: str, **kwargs) -> requests.Response:
        resp = self._session.get(self._wda_url(path), timeout=kwargs.get("timeout", 10))
        resp.raise_for_status()
        return resp

    def _wda_post(self, path: str, data: dict = None, **kwargs) -> requests.Response:
        resp = self._session.post(
            self._wda_url(path), json=data or {},
            timeout=kwargs.get("timeout", 10),
        )
        resp.raise_for_status()
        return resp

    def _screen_wh(self) -> tuple[int, int]:
        if not self._screen_size:
            info = self._session.get(f"{self.maestro_url}/device", timeout=5).json()
            self._screen_size = (info["screenWidth"], info["screenHeight"])
        return self._screen_size

    def _pct_to_px(self, point_str: str) -> tuple[int, int]:
        sw, sh = self._screen_wh()
        parts = point_str.replace("%", "").split(",")
        return int(sw * float(parts[0]) / 100), int(sh * float(parts[1]) / 100)

    def ensure_session(self, app_id: str = "", force_launch: bool = False):
        """确保 WDA session 就绪并启动 App。"""
        aid = app_id or self.app_id or "live.soulchill.ios"
        if not force_launch and self._sid:
            try:
                self._wda_post("/wda/apps/activate", {"bundleId": aid})
                logger.info("Session activated via WDA (app=%s)", aid)
                return
            except Exception as exc:
                logger.debug("WDA activate failed, falling back to launch: %s", exc)
        try:
            self._wda_post("/wda/apps/launch", {"bundleId": aid})
            logger.info("Session ensured via WDA (app=%s)", aid)
        except Exception as e:
            logger.warning("WDA launch failed: %s, trying maestro-runner", e)
            try:
                self._post("/launch", {"appId": aid})
                logger.info("Session ensured via maestro-runner (app=%s)", aid)
            except Exception as e2:
                logger.warning("maestro-runner launch also failed: %s", e2)

    def configure_mjpeg(
        self, framerate: int = 15, quality: int = 40, scale: int = 75,
    ):
        """通过 maestro-runner 已有的 WDA session 配置 MJPEG 参数。

        优先从 /status 获取 session ID。如果没有，等 ensure_session 后重试。
        """
        try:
            sid = self._get_wda_session_id(self._wda_port)
            if not sid:
                logger.warning("configure_mjpeg: no active session found, skipping")
                return

            resp = self._session.post(
                f"http://localhost:{self._wda_port}/session/{sid}/appium/settings",
                json={"settings": {
                    "mjpegServerFramerate": framerate,
                    "mjpegServerScreenshotQuality": quality,
                    "mjpegScalingFactor": scale,
                }},
                timeout=5,
            )
            if resp.status_code == 200:
                logger.info("MJPEG configured: fps=%d quality=%d scale=%d%%", framerate, quality, scale)
            else:
                logger.warning("MJPEG config response: %s", resp.text[:200])
        except Exception as e:
            logger.warning("configure_mjpeg failed: %s", e)

    def _get_wda_session_id(self, wda_port: int = 8432) -> str:
        """从 WDA /status 获取已有 session ID。"""
        try:
            resp = self._session.get(f"http://localhost:{wda_port}/status", timeout=5)
            data = resp.json()
            sid = data.get("sessionId") or ""
            if not sid and isinstance(data.get("value"), dict):
                sid = data["value"].get("sessionId", "")
            return sid or ""
        except Exception:
            return ""

    def start(self, app_id: str = "", *, clear_steps: bool = True):
        if clear_steps:
            self.steps.clear()
        self.is_recording = True
        if app_id:
            self.app_id = app_id
        self.ensure_session(self.app_id or app_id, force_launch=False)
        self.configure_mjpeg()
        logger.info(
            "Recording started (app_id=%s, clear_steps=%s, steps=%d)",
            self.app_id, clear_steps, len(self.steps),
        )

    def clear_steps(self) -> None:
        self.steps.clear()
        logger.info("Recording steps cleared")

    def stop(self):
        self.is_recording = False
        logger.info("Recording stopped (%d steps)", len(self.steps))

    def get_steps(self) -> list[dict]:
        return [s.to_dict() for s in self.steps]

    def delete_step(self, index: int) -> bool:
        if 0 <= index < len(self.steps):
            self.steps.pop(index)
            return True
        return False

    def update_step(self, index: int, updates: dict) -> bool:
        if 0 <= index < len(self.steps):
            step = self.steps[index]
            if "action" in updates:
                step.action = updates["action"]
            if "locator" in updates:
                step.locator = updates["locator"]
            if "params" in updates:
                step.params = updates["params"]
            return True
        return False

    def insert_step(self, index: int, action: str, locator: dict = None,
                    params: dict = None) -> bool:
        if 0 <= index <= len(self.steps):
            step = RecordedStep(
                action=action, locator=locator or {},
                params=params or {}, timestamp=time.time(),
            )
            self.steps.insert(index, step)
            return True
        return False

    def _capture_screenshot_b64(self) -> str:
        try:
            return self.screenshot_b64()
        except Exception:
            logger.warning("Failed to capture screenshot after action")
            return ""

    def _record(self, action: str, locator: dict, params: dict | None = None,
                capture: bool = True) -> RecordedStep:
        screenshot = self._capture_screenshot_b64() if capture else ""
        step = RecordedStep(
            action=action,
            locator=locator,
            params=params or {},
            timestamp=time.time(),
            screenshot_b64=screenshot,
        )
        if self.is_recording:
            self.steps.append(step)
        return step

    def _post(self, path: str, data: dict) -> dict:
        cleaned = {k: v for k, v in data.items() if v is not None}
        resp = self._session.post(
            f"{self.maestro_url}{path}", json=cleaned, timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    # ── 可录制操作 ──────────────────────────────────────────

    def _wda_tap_xy(self, x: int, y: int, long_press: bool = False) -> None:
        payload: dict = {"x": x, "y": y}
        if long_press:
            payload["duration"] = 1.5
        self._wda_post("/wda/tap", payload)

    def _wda_find_and_tap(
        self,
        value: str,
        long_press: bool = False,
        index: int | None = None,
        *,
        prefer_id: bool = True,
    ):
        strategies = ("accessibility id", "name") if prefer_id else ("name", "accessibility id")
        last_err: Exception | None = None
        for using in strategies:
            try:
                resp = self._wda_post("/elements", {"using": using, "value": value})
                elems = resp.json().get("value", [])
                if not elems:
                    continue
                pick_idx = index if index is not None and index < len(elems) else 0
                eid = elems[pick_idx]["ELEMENT"]
                if long_press:
                    self._wda_post(f"/wda/element/{eid}/touchAndHold", {"duration": 1.5})
                else:
                    self._wda_post(f"/element/{eid}/click")
                return
            except Exception as exc:
                last_err = exc
        raise RuntimeError(f"WDA find failed for {value!r}") from last_err

    def do_tap(
        self,
        locator: dict,
        long_press: bool = False,
        fallback_point: str | None = None,
    ) -> RecordedStep:
        """执行 tap 并录制（直连 WDA，低延迟）。"""
        action = "long_press" if long_press else "tap"
        tapped = False
        try:
            if "point" in locator:
                x, y = self._pct_to_px(locator["point"])
                self._wda_tap_xy(x, y, long_press=long_press)
                tapped = True
            elif "id" in locator:
                idx = locator.get("index")
                if idx is not None:
                    idx = int(idx)
                self._wda_find_and_tap(
                    locator["id"], long_press=long_press, index=idx, prefer_id=True,
                )
                tapped = True
            elif "text" in locator:
                self._wda_find_and_tap(
                    locator["text"], long_press=long_press, prefer_id=False,
                )
                tapped = True
        except Exception as exc:
            logger.warning("Tap by locator %s failed: %s", locator, exc)

        if not tapped and fallback_point:
            x, y = self._pct_to_px(fallback_point)
            self._wda_tap_xy(x, y, long_press=long_press)
            logger.info("Tap fallback to point %s", fallback_point)
            tapped = True

        if not tapped:
            raise RuntimeError(f"Tap failed for locator {locator}")

        time.sleep(0.2)
        return self._record(action, locator, capture=False)

    def do_input(self, text: str) -> RecordedStep:
        self._wda_post("/wda/keys", {"value": list(text)})
        time.sleep(0.2)
        return self._record("input", {}, {"text": text})

    def do_erase(self, characters: int = 50) -> RecordedStep:
        self._wda_post("/wda/keys", {"value": ["\b"] * characters})
        time.sleep(0.2)
        return self._record("erase", {}, {"characters": characters})

    def do_swipe(self, direction: str = None, start: str = None,
                 end: str = None, duration: int = 500) -> RecordedStep:
        if start and end:
            sx, sy = self._pct_to_px(start)
            ex, ey = self._pct_to_px(end)
            self._wda_post("/wda/dragfromtoforduration", {
                "fromX": sx, "fromY": sy, "toX": ex, "toY": ey,
                "duration": duration / 1000.0,
            })
        elif direction:
            self._post("/swipe", {"direction": direction, "duration": duration})
        time.sleep(0.3)
        params = {}
        if direction:
            params["direction"] = direction
        if start and end:
            params["start"] = start
            params["end"] = end
        params["duration"] = duration
        return self._record("swipe", {}, params)

    def do_scroll(self, direction: str = "DOWN") -> RecordedStep:
        sw, sh = self._screen_wh()
        cx, cy = sw // 2, sh // 2
        dist = sh // 3
        offsets = {"UP": (0, -dist), "DOWN": (0, dist), "LEFT": (-dist, 0), "RIGHT": (dist, 0)}
        dx, dy = offsets.get(direction.upper(), (0, dist))
        self._wda_post("/wda/dragfromtoforduration", {
            "fromX": cx, "fromY": cy,
            "toX": cx + dx, "toY": cy + dy,
            "duration": 0.5,
        })
        time.sleep(0.3)
        return self._record("scroll", {}, {"direction": direction})

    def do_back(self) -> RecordedStep:
        self._wda_post("/wda/pressButton", {"name": "home"})
        time.sleep(0.3)
        return self._record("back", {})

    def do_launch(self, app_id: str) -> RecordedStep:
        self.app_id = app_id
        self._wda_post("/wda/apps/launch", {"bundleId": app_id})
        time.sleep(1.0)
        return self._record("launch", {}, {"app_id": app_id})

    def do_stop_app(self, app_id: str) -> RecordedStep:
        self._wda_post("/wda/apps/terminate", {"bundleId": app_id})
        time.sleep(0.5)
        return self._record("stop", {}, {"app_id": app_id})

    def do_press_key(self, key: str) -> RecordedStep:
        self._wda_post("/wda/pressButton", {"name": key.lower()})
        time.sleep(0.3)
        return self._record("press_key", {}, {"key": key})

    # ── 仅录制（不执行真实操作）──────────────────────────────

    def add_sleep(self, seconds: int = 5) -> RecordedStep:
        return self._record("sleep", {}, {"seconds": seconds}, capture=False)

    def add_wait(self, locator: dict, timeout: int = 10000) -> RecordedStep:
        return self._record("wait", locator, {"timeout": timeout}, capture=False)

    def add_assert_visible(self, locator: dict) -> RecordedStep:
        return self._record("assert_visible", locator, capture=False)

    def add_assert_not_visible(self, locator: dict) -> RecordedStep:
        return self._record("assert_not_visible", locator, capture=False)

    # ── 页面变化检测 ──────────────────────────────────────────

    def _snapshot_source(self) -> str:
        """获取当前 UI source XML（用于变化检测）。"""
        try:
            return self.source()
        except Exception as e:
            logger.warning("_snapshot_source failed: %s", e)
            return ""

    @staticmethod
    def _extract_key_elements(xml_str: str) -> dict[str, dict]:
        """从 source XML 中提取关键元素，返回 {signature: element_info}。"""
        if not xml_str:
            return {}
        result = {}
        try:
            root = ET.fromstring(xml_str)
        except ET.ParseError:
            return {}

        def _walk(node: ET.Element) -> None:
            etype = node.attrib.get("type", "")
            if etype not in _KEY_ELEM_TYPES:
                for child in node:
                    _walk(child)
                return
            visible = node.attrib.get("visible") == "true"
            if not visible:
                for child in node:
                    _walk(child)
                return
            name = node.attrib.get("name", "")
            label = node.attrib.get("label", "")
            value = node.attrib.get("value", "")
            sig = f"{etype}|{name}|{label}"
            if name or label or value:
                result[sig] = {
                    "type": etype,
                    "name": name,
                    "label": label,
                    "value": value,
                }
            for child in node:
                _walk(child)

        _walk(root)
        return result

    def detect_page_change(self, before_xml: str, after_xml: str) -> list[dict]:
        """对比操作前后的 source XML，检测新出现的关键元素作为断言建议。

        Returns:
            list of {"type": "id"|"text", "value": str, "element_type": str}
        """
        if not before_xml or not after_xml:
            return []
        before_elems = self._extract_key_elements(before_xml)
        after_elems = self._extract_key_elements(after_xml)

        new_sigs = set(after_elems.keys()) - set(before_elems.keys())
        if not new_sigs:
            return []

        suggestions: list[dict] = []
        seen_values: set[str] = set()

        for sig in new_sigs:
            info = after_elems[sig]
            name = info["name"]
            label = info["label"]
            etype = info["type"]

            if name and name not in seen_values:
                seen_values.add(name)
                suggestions.append({
                    "type": "id",
                    "value": name,
                    "element_type": etype,
                })
            elif label and label not in seen_values:
                seen_values.add(label)
                suggestions.append({
                    "type": "text",
                    "value": label,
                    "element_type": etype,
                })

        suggestions.sort(key=lambda s: (0 if s["type"] == "id" else 1, s["value"]))
        return suggestions[:10]

    _PAGE_KEYWORDS = {"page", "screen", "view", "container", "nav", "tab_"}
    _DECO_KEYWORDS = {"icon", "bg", "background", "shadow", "separator", "line", "color", "logo", "bottom"}

    @classmethod
    def _id_sort_priority(cls, id_str: str) -> int:
        """页面级 id 排最前（0），普通控件居中（1），装饰性元素排后（2）。"""
        lower = id_str.lower()
        for kw in cls._PAGE_KEYWORDS:
            if kw in lower:
                return 0
        for kw in cls._DECO_KEYWORDS:
            if kw in lower:
                return 2
        return 1

    @classmethod
    def extract_page_ids(cls, xml_str: str) -> list[dict]:
        """从当前页面 source 中提取所有有意义的可见 id（accessibilityIdentifier）。

        Returns:
            list of {"id": str, "element_type": str, "is_page_id": bool}，
            按页面级 > 普通控件 > 装饰性排序，同级内按字母排序。
        """
        if not xml_str:
            return []
        try:
            root = ET.fromstring(xml_str)
        except ET.ParseError:
            return []

        seen: set[str] = set()
        result: list[dict] = []
        _ROOT_TYPES = {"XCUIElementTypeApplication", "XCUIElementTypeWindow"}

        def _walk(node: ET.Element) -> None:
            etype = node.attrib.get("type", "")
            if etype in _ROOT_TYPES:
                for child in node:
                    _walk(child)
                return
            visible = node.attrib.get("visible") == "true"
            name = node.attrib.get("name", "")
            if visible and name and name not in seen:
                seen.add(name)
                priority = cls._id_sort_priority(name)
                result.append({
                    "id": name,
                    "element_type": etype,
                    "is_page_id": priority == 0,
                })
            for child in node:
                _walk(child)

        _walk(root)
        result.sort(key=lambda x: (cls._id_sort_priority(x["id"]), x["id"]))
        return result

    # ── 查询（不录制）────────────────────────────────────────

    def screenshot_raw(self) -> bytes:
        resp = self._wda_get("/screenshot", timeout=10)
        data = resp.json().get("value", "")
        return base64.b64decode(data)

    def screenshot_b64(self) -> str:
        resp = self._wda_get("/screenshot", timeout=10)
        return resp.json().get("value", "")

    def source(self) -> str:
        """获取 WDA UI 层级 XML。大页面可能需 10-20s，失败时降级 maestro-runner。"""
        try:
            resp = self._wda_get("/source", timeout=45)
            data = resp.json()
            return data.get("value", resp.text)
        except Exception as exc:
            logger.warning("WDA source failed: %s, trying maestro-runner", exc)
            resp = self._session.get(f"{self.maestro_url}/source", timeout=60)
            resp.raise_for_status()
            return resp.text

    def device_info(self) -> dict:
        resp = self._session.get(f"{self.maestro_url}/device", timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def health(self) -> dict:
        resp = self._session.get(f"{self.maestro_url}/health", timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def window_size(self) -> tuple[int, int]:
        """返回 (width, height)。"""
        info = self.device_info()
        w = info.get("screenWidth", 0) or info.get("windowWidth", 0)
        h = info.get("screenHeight", 0) or info.get("windowHeight", 0)
        if w and h:
            return w, h
        health = self.health()
        w = health.get("screenWidth", 393)
        h = health.get("screenHeight", 852)
        return w, h
