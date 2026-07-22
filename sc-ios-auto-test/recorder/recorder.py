"""Case 录制核心引擎 — 管理录制状态、执行操作并记录步骤。

通过 maestro-runner serve HTTP API 执行真实操作，同时维护有序的步骤列表。
配合 element_picker 实现坐标反向元素定位，配合 codegen 实现代码导出。
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Optional

import requests

from .codegen.action_names import FORCE_RECORD_ACTIONS, normalize_action
from .platform import default_app_id, get_platform, is_android

logger = logging.getLogger(__name__)

_WDA_PORT_CANDIDATES = (8282, 8432, 8386, 8100, 8200, 8300, 8400, 8500)
_MAESTRO_NON_WDA_PORTS = {9900, 9100, 3200, 3100}
_WDA_RETRY_COUNT = 3
_WDA_RETRY_BASE_DELAY = 0.5
_ACTION_SETTLE_SEC = 0.2
_ACTION_SETTLE_SEC_ANDROID = 0.08
_POST_LAUNCH_SETTLE_SEC = 1.2
_ACTIVATE_SETTLE_SEC = 0.4


def is_wda_ready(port: int) -> bool:
    """Check whether WDA on the given local forwarded port accepts commands."""
    try:
        resp = requests.get(f"http://localhost:{port}/status", timeout=3)
        if not resp.ok:
            return False
        data = resp.json()
        value = data.get("value") or {}
        return bool(value.get("ready") or value.get("state") == "success")
    except requests.RequestException:
        return False


def probe_wda_command_channel(port: int, session_id: str = "") -> bool:
    """Deep probe: /status ready and command port can serve a lightweight request."""
    if not is_wda_ready(port):
        return False
    try:
        sid = session_id
        if not sid:
            resp = requests.get(f"http://localhost:{port}/status", timeout=3)
            data = resp.json()
            sid = data.get("sessionId") or ""
            if not sid and isinstance(data.get("value"), dict):
                sid = data["value"].get("sessionId", "")
        if not sid:
            return True
        resp = requests.get(
            f"http://localhost:{port}/session/{sid}/window/size",
            timeout=6,
        )
        return resp.ok
    except requests.RequestException:
        return False


def _wda_port_ready(port: int) -> bool:
    return is_wda_ready(port)


def _ports_from_maestro_process() -> list[int]:
    """Read TCP listen ports owned by maestro-runner (excluding serve/MJPEG ports)."""
    try:
        pid_result = subprocess.run(
            ["sh", "-c", "lsof -tiTCP:9900 -sTCP:LISTEN 2>/dev/null | head -1"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        pid = pid_result.stdout.strip()
        if not pid:
            return []
        listen_result = subprocess.run(
            ["lsof", "-Pan", f"-p{pid}", "-iTCP", "-sTCP:LISTEN"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        ports: list[int] = []
        for line in listen_result.stdout.splitlines()[1:]:
            parts = line.split()
            if len(parts) < 9:
                continue
            addr = parts[8]
            if ":" not in addr:
                continue
            port_str = addr.rsplit(":", 1)[-1]
            if not port_str.isdigit():
                continue
            port = int(port_str)
            if port not in _MAESTRO_NON_WDA_PORTS:
                ports.append(port)
        return ports
    except (subprocess.SubprocessError, ValueError) as exc:
        logger.debug("Failed to inspect maestro listen ports: %s", exc)
        return []


def _port_from_serve_log() -> int | None:
    log_path = os.path.join(os.path.dirname(__file__), "..", "logs", "maestro-serve.log")
    if not os.path.isfile(log_path):
        return None
    try:
        with open(log_path, "rb") as f:
            content = f.read()[-200_000:].decode("utf-8", errors="ignore")
        matches = re.findall(r"WDA port:\s*(\d+)", content)
        if matches:
            return int(matches[-1])
    except (OSError, ValueError) as exc:
        logger.debug("Failed to parse maestro serve log: %s", exc)
    return None


def detect_wda_port(default: int = 8432) -> int:
    """Resolve WDA port: env WDA_PORT, maestro listen ports, serve log, then candidates."""
    env_port = os.environ.get("WDA_PORT")
    if env_port:
        port = int(env_port)
        if _wda_port_ready(port):
            return port

    for port in _ports_from_maestro_process():
        if _wda_port_ready(port):
            logger.info("Auto-detected WDA port from maestro process: %d", port)
            return port

    log_port = _port_from_serve_log()
    if log_port and _wda_port_ready(log_port):
        logger.info("Auto-detected WDA port from serve log: %d", log_port)
        return log_port

    if _wda_port_ready(default):
        return default
    for port in _WDA_PORT_CANDIDATES:
        if port != default and _wda_port_ready(port):
            logger.info("Auto-detected WDA port: %d", port)
            return port
    return log_port or default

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

_ANDROID_KEY_CLASSES = {
    "android.widget.Button",
    "android.widget.TextView",
    "android.widget.EditText",
    "android.widget.ImageView",
    "android.widget.ImageButton",
    "android.view.View",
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
        self._platform = get_platform()
        self.timeout = timeout
        self._action_session = requests.Session()
        self._screen_session = requests.Session()
        self._action_lock = threading.Lock()
        self._screen_lock = threading.Lock()
        self.steps: list[RecordedStep] = []
        self.is_recording: bool = False
        self.app_id: str = ""
        self._sid: str = ""
        self._screen_size: tuple[int, int] | None = None

        if is_android():
            self._wda_port = 0
            self._wda_base = ""
            logger.info("Recorder backend: maestro-runner (Android)")
        else:
            resolved = wda_port if wda_port is not None else detect_wda_port()
            self._wda_port = resolved
            self._wda_base = f"http://localhost:{resolved}"
            logger.info("Recorder backend: WDA direct (iOS, port=%d)", resolved)

    @contextmanager
    def _http_action(self):
        """Serialize maestro action/source requests (tap, input, hierarchy)."""
        with self._action_lock:
            yield self._action_session

    @contextmanager
    def _http_screen(self):
        """Separate session for screenshots so polling does not block taps."""
        with self._screen_lock:
            yield self._screen_session

    def _action_settle_sec(self) -> float:
        return _ACTION_SETTLE_SEC_ANDROID if is_android() else _ACTION_SETTLE_SEC

    @staticmethod
    def _normalize_source_text(text: str) -> str:
        stripped = (text or "").lstrip()
        if not stripped or stripped.startswith("<"):
            return text
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                val = data.get("value") or data.get("source") or data.get("xml")
                if isinstance(val, str):
                    return val
        except json.JSONDecodeError:
            pass
        return text

    @property
    def _wda_sid(self) -> str:
        """获取 WDA session ID（缓存 + 自动刷新 + 无 session 时自动创建）。"""
        if not self._sid:
            self._sid = self._get_wda_session_id(self._wda_port)
        if not self._sid:
            self._sid = self._create_wda_session()
        return self._sid

    def _invalidate_session(self) -> None:
        self._sid = ""
        self._screen_size = None

    def _create_wda_session(self, app_id: str = "") -> str:
        """为 maestro 托管的 WDA 创建 session（/status 无 sessionId 时）。"""
        aid = app_id or self.app_id or "live.soulchill.ios"
        payload = {
            "capabilities": {
                "alwaysMatch": {
                    "bundleId": aid,
                    "shouldWaitForQuiescence": False,
                }
            }
        }
        with self._http_action() as s:
            resp = s.post(
                f"{self._wda_base}/session", json=payload, timeout=60,
            )
        resp.raise_for_status()
        body = resp.json()
        sid = body.get("sessionId") or ""
        if not sid and isinstance(body.get("value"), dict):
            sid = body["value"].get("sessionId", "")
        logger.info("WDA session created (app=%s, sid=%s)", aid, sid[:12] if sid else "?")
        time.sleep(_POST_LAUNCH_SETTLE_SEC)
        return sid

    def _wda_url(self, path: str) -> str:
        return f"{self._wda_base}/session/{self._wda_sid}{path}"

    def _wda_request(
        self, method: str, path: str, data: dict | None = None, **kwargs,
    ) -> requests.Response:
        """WDA 请求带重试；失败时刷新 session 后重试。"""
        last_exc: Exception | None = None
        timeout = kwargs.get("timeout", 15)
        retries = kwargs.pop("retries", _WDA_RETRY_COUNT)
        for attempt in range(retries):
            try:
                url = self._wda_url(path)
                with self._http_action() as s:
                    if method == "GET":
                        resp = s.get(url, timeout=timeout)
                    else:
                        resp = s.post(url, json=data or {}, timeout=timeout)
                if resp.status_code in (404, 500, 502, 503):
                    body = resp.text.lower()
                    if "session" in body or "invalid" in body or resp.status_code == 404:
                        logger.warning(
                            "WDA %s %s failed (HTTP %d), refreshing session (attempt %d)",
                            method, path, resp.status_code, attempt + 1,
                        )
                        self._invalidate_session()
                        time.sleep(_WDA_RETRY_BASE_DELAY * (attempt + 1))
                        continue
                resp.raise_for_status()
                return resp
            except requests.RequestException as exc:
                last_exc = exc
                logger.warning(
                    "WDA %s %s error: %s (attempt %d/%d)",
                    method, path, exc, attempt + 1, retries,
                )
                self._invalidate_session()
                time.sleep(_WDA_RETRY_BASE_DELAY * (attempt + 1))
        if last_exc:
            raise last_exc
        raise RuntimeError(f"WDA {method} {path} failed after {retries} retries")

    def _wda_get(self, path: str, **kwargs) -> requests.Response:
        return self._wda_request("GET", path, **kwargs)

    def _wda_post(self, path: str, data: dict = None, **kwargs) -> requests.Response:
        return self._wda_request("POST", path, data=data, **kwargs)

    def _screen_wh(self) -> tuple[int, int]:
        if not self._screen_size:
            with self._http_action() as s:
                info = s.get(f"{self.maestro_url}/device", timeout=5).json()
            self._screen_size = (info["screenWidth"], info["screenHeight"])
        return self._screen_size

    def _pct_to_px(self, point_str: str) -> tuple[int, int]:
        sw, sh = self._screen_wh()
        parts = point_str.replace("%", "").split(",")
        return int(sw * float(parts[0]) / 100), int(sh * float(parts[1]) / 100)

    def ensure_session(self, app_id: str = "", force_launch: bool = False):
        """确保 session 就绪并启动 App。"""
        aid = app_id or self.app_id or default_app_id()
        if is_android():
            self._post("/launch", {"appId": aid})
            time.sleep(_POST_LAUNCH_SETTLE_SEC)
            try:
                self._screen_size = self.window_size()
            except Exception as exc:
                logger.debug("Android screen size probe skipped: %s", exc)
            logger.info("Session ensured via maestro-runner (Android, app=%s)", aid)
            return
        if not force_launch and self._sid:
            try:
                self._wda_post("/wda/apps/activate", {"bundleId": aid}, timeout=15)
                time.sleep(_ACTIVATE_SETTLE_SEC)
                logger.info("Session activated via WDA (app=%s)", aid)
                return
            except Exception as exc:
                logger.debug("WDA activate failed, falling back to launch: %s", exc)
        for attempt in range(_WDA_RETRY_COUNT):
            try:
                self._wda_post("/wda/apps/launch", {"bundleId": aid}, timeout=30)
                time.sleep(_POST_LAUNCH_SETTLE_SEC)
                logger.info("Session ensured via WDA (app=%s)", aid)
                return
            except Exception as e:
                logger.warning(
                    "WDA launch failed (attempt %d/%d): %s",
                    attempt + 1, _WDA_RETRY_COUNT, e,
                )
                self._invalidate_session()
                time.sleep(_WDA_RETRY_BASE_DELAY * (attempt + 1))
        try:
            self._post("/launch", {"appId": aid})
            time.sleep(_POST_LAUNCH_SETTLE_SEC)
            logger.info("Session ensured via maestro-runner (app=%s)", aid)
        except Exception as e2:
            logger.warning("maestro-runner launch also failed: %s", e2)

    def configure_mjpeg(
        self, framerate: int = 15, quality: int = 40, scale: int = 75,
    ):
        """通过 WDA session 配置 MJPEG 参数（仅 iOS）。"""
        if is_android():
            return
        try:
            sid = self._get_wda_session_id(self._wda_port)
            if not sid:
                logger.warning("configure_mjpeg: no active session found, skipping")
                return

            with self._http_action() as s:
                resp = s.post(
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
            with self._http_action() as s:
                resp = s.get(f"http://localhost:{wda_port}/status", timeout=5)
            data = resp.json()
            sid = data.get("sessionId") or ""
            if not sid and isinstance(data.get("value"), dict):
                sid = data["value"].get("sessionId", "")
            return sid or ""
        except requests.RequestException:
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

    def load_steps(self, step_dicts: list[dict], *, stop_recording: bool = True) -> None:
        """从已保存用例回填步骤（用于二次编辑）。"""
        self.steps.clear()
        for item in step_dicts:
            action = normalize_action(str(item.get("action") or ""))
            if not action:
                continue
            self.steps.append(RecordedStep(
                action=action,
                locator=dict(item.get("locator") or {}),
                params=dict(item.get("params") or {}),
                timestamp=float(item.get("timestamp") or time.time()),
            ))
        if stop_recording:
            self.is_recording = False
        logger.info("Loaded %d steps into recorder", len(self.steps))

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
                step.action = normalize_action(updates["action"])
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
                action=normalize_action(action), locator=locator or {},
                params=params or {}, timestamp=time.time(),
            )
            self.steps.insert(index, step)
            return True
        return False

    def move_step(self, from_index: int, to_index: int) -> bool:
        n = len(self.steps)
        if n == 0 or not (0 <= from_index < n) or not (0 <= to_index < n):
            return False
        if from_index == to_index:
            return True
        step = self.steps.pop(from_index)
        self.steps.insert(to_index, step)
        return True

    def _capture_screenshot_b64(self) -> str:
        try:
            return self.screenshot_b64()
        except Exception:
            logger.warning("Failed to capture screenshot after action")
            return ""

    def _record(self, action: str, locator: dict, params: dict | None = None,
                capture: bool = True) -> RecordedStep:
        action = normalize_action(action)
        screenshot = self._capture_screenshot_b64() if capture else ""
        step = RecordedStep(
            action=action,
            locator=locator,
            params=params or {},
            timestamp=time.time(),
            screenshot_b64=screenshot,
        )
        if self.is_recording or action in FORCE_RECORD_ACTIONS:
            self.steps.append(step)
        return step

    def _post(self, path: str, data: dict) -> dict:
        cleaned = {k: v for k, v in data.items() if v is not None}
        with self._http_action() as s:
            resp = s.post(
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
        """通过 WDA 查找元素并 tap，支持 index 与多策略回退。"""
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

    def _maestro_tap(self, locator: dict, long_press: bool = False) -> None:
        payload: dict = {"longPress": long_press, "optional": False}
        if "point" in locator:
            payload["point"] = locator["point"]
        elif "id" in locator:
            payload["id"] = locator["id"]
            if "index" in locator:
                payload["index"] = str(locator["index"])
        elif "text" in locator:
            payload["text"] = locator["text"]
        else:
            raise RuntimeError(f"Invalid tap locator: {locator}")
        result = self._post("/tap", payload)
        if not result.get("success", True):
            raise RuntimeError(result.get("error") or result.get("message") or "tap failed")

    def do_tap(
        self,
        locator: dict,
        long_press: bool = False,
        fallback_point: str | None = None,
    ) -> RecordedStep:
        """执行 tap 并录制。"""
        action = "long_press" if long_press else "tap"
        tapped = False

        if is_android():
            exec_loc = dict(locator)
            if not exec_loc and fallback_point:
                exec_loc = {"point": fallback_point}
            # 录制保留 id/text，执行优先用坐标（UIAutomator 查 id 较慢）
            if fallback_point and ("id" in exec_loc or "text" in exec_loc):
                exec_loc = {"point": fallback_point}
            try:
                self._maestro_tap(exec_loc, long_press=long_press)
                tapped = True
            except Exception as exc:
                if fallback_point:
                    self._maestro_tap({"point": fallback_point}, long_press=long_press)
                    tapped = True
                else:
                    raise RuntimeError(f"Tap failed for locator {locator}") from exc
            time.sleep(self._action_settle_sec())
            return self._record(action, locator, capture=False)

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

        time.sleep(self._action_settle_sec())
        return self._record(action, locator, capture=False)

    def do_input(self, text: str) -> RecordedStep:
        if is_android():
            self._post("/input", {"text": text})
        else:
            self._wda_post("/wda/keys", {"value": list(text)})
        time.sleep(self._action_settle_sec())
        return self._record("input", {}, {"text": text}, capture=False)

    def do_erase(self, characters: int = 50) -> RecordedStep:
        if is_android():
            self._post("/erase", {"characters": characters})
        else:
            self._wda_post("/wda/keys", {"value": ["\b"] * characters})
        time.sleep(self._action_settle_sec())
        return self._record("erase", {}, {"characters": characters})

    def do_swipe(self, direction: str = None, start: str = None,
                 end: str = None, duration: int = 500) -> RecordedStep:
        if is_android():
            payload: dict = {"duration": duration}
            if start and end:
                payload["start"] = start
                payload["end"] = end
            elif direction:
                payload["direction"] = direction
            self._post("/swipe", payload)
        else:
            if start and end:
                sx, sy = self._pct_to_px(start)
                ex, ey = self._pct_to_px(end)
                self._wda_post("/wda/dragfromtoforduration", {
                    "fromX": sx, "fromY": sy, "toX": ex, "toY": ey,
                    "duration": duration / 1000.0,
                })
            elif direction:
                self._post("/swipe", {"direction": direction, "duration": duration})
        time.sleep(self._action_settle_sec())
        params = {}
        if direction:
            params["direction"] = direction
        if start and end:
            params["start"] = start
            params["end"] = end
        params["duration"] = duration
        return self._record("swipe", {}, params)

    def do_scroll(self, direction: str = "DOWN") -> RecordedStep:
        if is_android():
            self._post("/scroll", {"direction": direction})
        else:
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
        time.sleep(self._action_settle_sec())
        return self._record("scroll", {}, {"direction": direction})

    def do_back(self) -> RecordedStep:
        if is_android():
            self._post("/back", {})
        else:
            self._wda_post("/wda/pressButton", {"name": "home"})
        time.sleep(self._action_settle_sec())
        return self._record("back", {})

    def do_launch(self, app_id: str) -> RecordedStep:
        self.app_id = app_id
        if is_android():
            self._post("/launch", {"appId": app_id})
        else:
            self._wda_post("/wda/apps/launch", {"bundleId": app_id}, timeout=30)
        time.sleep(_POST_LAUNCH_SETTLE_SEC)
        return self._record("launch", {}, {"app_id": app_id})

    def do_stop_app(self, app_id: str) -> RecordedStep:
        if is_android():
            self._post("/stop", {"appId": app_id})
        else:
            self._wda_post("/wda/apps/terminate", {"bundleId": app_id})
        time.sleep(self._action_settle_sec())
        return self._record("stop", {}, {"app_id": app_id})

    def do_press_key(self, key: str) -> RecordedStep:
        self._wda_post("/wda/pressButton", {"name": key.lower()})
        time.sleep(self._action_settle_sec())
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
    def _is_android_xml(xml_str: str) -> bool:
        stripped = xml_str.lstrip()
        return stripped.startswith("<hierarchy") or 'resource-id="' in stripped[:500]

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

        if Recorder._is_android_xml(xml_str):
            def _walk_android(node: ET.Element) -> None:
                elem_class = node.attrib.get("class", "")
                if elem_class not in _ANDROID_KEY_CLASSES and not node.attrib.get("content-desc"):
                    for child in node:
                        _walk_android(child)
                    return
                displayed = node.attrib.get("displayed", "true") != "false"
                if not displayed:
                    for child in node:
                        _walk_android(child)
                    return
                content_desc = node.attrib.get("content-desc", "")
                resource_id = node.attrib.get("resource-id", "")
                text = node.attrib.get("text", "")
                name = content_desc
                if not name and resource_id:
                    name = resource_id.rsplit("/", 1)[-1]
                sig = f"{elem_class}|{name}|{text}"
                if name or text:
                    result[sig] = {
                        "type": elem_class,
                        "name": name,
                        "label": text,
                        "value": text,
                    }
                for child in node:
                    _walk_android(child)

            _walk_android(root)
            return result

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

        if cls._is_android_xml(xml_str):
            seen: set[str] = set()
            result: list[dict] = []

            def _walk_android(node: ET.Element) -> None:
                content_desc = node.attrib.get("content-desc", "")
                resource_id = node.attrib.get("resource-id", "")
                displayed = node.attrib.get("displayed", "true") != "false"
                name = content_desc
                if not name and resource_id:
                    name = resource_id.rsplit("/", 1)[-1]
                if displayed and name and name not in seen:
                    seen.add(name)
                    priority = cls._id_sort_priority(name)
                    result.append({
                        "id": name,
                        "element_type": node.attrib.get("class", ""),
                        "is_page_id": priority == 0,
                    })
                for child in node:
                    _walk_android(child)

            _walk_android(root)
            result.sort(key=lambda x: (cls._id_sort_priority(x["id"]), x["id"]))
            return result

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
        if is_android():
            with self._http_screen() as s:
                resp = s.get(
                    f"{self.maestro_url}/screenshot?raw=true", timeout=12,
                )
            resp.raise_for_status()
            return resp.content
        resp = self._wda_get("/screenshot", timeout=20)
        data = resp.json().get("value", "")
        return base64.b64decode(data)

    def screenshot_b64(self) -> str:
        if is_android():
            return base64.b64encode(self.screenshot_raw()).decode("ascii")
        resp = self._wda_get("/screenshot", timeout=20)
        return resp.json().get("value", "")

    def source(self, *, timeout: int = 25) -> str:
        """获取 UI 层级 XML。"""
        if is_android():
            with self._http_action() as s:
                resp = s.get(f"{self.maestro_url}/source", timeout=timeout)
            resp.raise_for_status()
            return self._normalize_source_text(resp.text)
        try:
            resp = self._wda_get("/source", timeout=timeout, retries=1)
            data = resp.json()
            return self._normalize_source_text(data.get("value", resp.text))
        except Exception as exc:
            logger.warning("WDA source failed: %s, trying maestro-runner", exc)
            time.sleep(1.0)
            with self._http_action() as s:
                resp = s.get(f"{self.maestro_url}/source", timeout=90)
            resp.raise_for_status()
            return self._normalize_source_text(resp.text)

    def device_info(self) -> dict:
        for attempt in range(_WDA_RETRY_COUNT):
            try:
                with self._http_action() as s:
                    resp = s.get(
                        f"{self.maestro_url}/device", timeout=self.timeout,
                    )
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as exc:
                if attempt + 1 >= _WDA_RETRY_COUNT:
                    raise
                logger.warning("device_info failed (attempt %d): %s", attempt + 1, exc)
                time.sleep(_WDA_RETRY_BASE_DELAY * (attempt + 1))
        raise RuntimeError("device_info failed")

    def health(self) -> dict:
        with self._http_action() as s:
            resp = s.get(f"{self.maestro_url}/health", timeout=self.timeout)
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
