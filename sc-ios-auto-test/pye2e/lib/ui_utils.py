"""用例 UI 操作辅助 — 在 Maestro 客户端之上补中文步骤描述与断言信息。"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lib.maestro import Maestro

logger = logging.getLogger(__name__)


class UIHelper:
    """轻量封装 Maestro 常用操作，便于用例内按步骤书写。"""

    def __init__(self, maestro: "Maestro"):
        self.m = maestro

    def tap_element(
        self,
        element_id: str,
        *,
        index: str | int | None = None,
        desc: str = "",
    ) -> None:
        """点击 accessibility id 元素。"""
        kwargs: dict = {"id": element_id}
        if index is not None:
            kwargs["index"] = str(index)
        self.m.tap(**kwargs)
        if desc:
            logger.info("[操作] %s", desc)

    def tap_point(self, point: str, *, desc: str = "") -> None:
        """点击百分比坐标，如 ``70%,17%``。"""
        self.m.tap(point=point)
        if desc:
            logger.info("[操作] %s", desc)

    def tap_xy(self, x: float, y: float, *, desc: str = "") -> None:
        """点击 0~1 归一化坐标（内部转百分比）。"""
        point = f"{x * 100:.0f}%,{y * 100:.0f}%"
        self.tap_point(point, desc=desc)

    def element_exists(
        self,
        *,
        id: str | None = None,
        text: str | None = None,
        timeout: int = 0,
    ) -> bool:
        """检查元素是否可见。"""
        return self.m.is_visible(text, id=id, timeout=timeout)

    def wait_for_element(
        self,
        *,
        id: str | None = None,
        text: str | None = None,
        timeout: int = 5000,
        message: str = "",
    ) -> None:
        """等待元素出现；超时抛出带中文说明的断言错误。"""
        try:
            self.m.wait_for(text, id=id, timeout=timeout)
        except Exception as exc:
            target = id or text or "?"
            raise AssertionError(message or f"等待元素超时: {target}") from exc

    def assert_visible(
        self,
        *,
        id: str | None = None,
        text: str | None = None,
        message: str = "",
    ) -> None:
        """断言元素可见。"""
        try:
            self.m.assert_visible(text, id=id)
        except AssertionError as exc:
            target = id or text or "?"
            raise AssertionError(message or f"元素不可见: {target}") from exc

    def swipe(
        self,
        start: str,
        end: str,
        *,
        duration: int = 500,
        desc: str = "",
    ) -> None:
        """百分比坐标滑动，如 start/end ``69%,63%``。"""
        self.m.swipe(start=start, end=end, duration=duration)
        if desc:
            logger.info("[操作] %s", desc)

    def tap_and_wait(
        self,
        *,
        tap_id: str | None = None,
        tap_point: str | None = None,
        wait_id: str | None = None,
        wait_text: str | None = None,
        timeout: int = 5000,
        step_desc: str = "",
    ) -> None:
        """点击后等待目标元素出现。"""
        if tap_id:
            self.tap_element(tap_id, desc=step_desc)
        elif tap_point:
            self.tap_point(tap_point, desc=step_desc)
        else:
            raise ValueError("tap_and_wait 需要 tap_id 或 tap_point")
        self.wait_for_element(
            id=wait_id,
            text=wait_text,
            timeout=timeout,
            message=f"{step_desc or '操作'}后未出现目标元素",
        )
