"""统一弹窗处理器 — 所有弹窗处理的唯一执行入口。

用法:
    from lib.popup_handler import PopupHandler

    handler = PopupHandler(m)
    handler.dismiss_all()       # 循环清除所有弹窗
    handler.dismiss_one()       # 关闭一个弹窗
    handler.close_h5()          # H5 弹窗三级降级
    handler.dismiss_system()    # OCR 处理系统弹窗
"""

import logging
import time

from .popup_rules import (
    POPUP_ACTIONS,
    TEXT_FALLBACK_ACTIONS,
    ID_FALLBACK_ACTIONS,
    H5_CLOSE_CHAIN,
    SYSTEM_POPUP_KEYWORDS,
    OCR_FALLBACK_KEYWORDS,
    TEMPLATE_CLOSE_BUTTONS,
)
from .template_match import find_template

logger = logging.getLogger(__name__)


class PopupHandler:
    """统一弹窗处理器。所有弹窗处理逻辑的单一入口。"""

    def __init__(self, maestro):
        self.m = maestro

    # ── 公开 API ──────────────────────────────────────────────

    def dismiss_one(self) -> bool:
        """检测并关闭一个弹窗。返回 True=成功关闭了弹窗。

        优先级: 模板匹配(~0.35s) → 系统弹窗(OCR) → check_ui 规则 → 文字兜底 → ID 兜底 → OCR 兜底
        模板匹配最快（截图0.3s + 匹配0.04s），放最前面避免等待 WDA source(2s)。
        """
        if self._dismiss_by_template():
            return True
        try:
            xml = self.m.source()
        except Exception:
            xml = ""
        if self._xml_shows_obscured(xml):
            return self._dismiss_system_ocr()
        if self._dismiss_by_rules():
            return True
        if self._dismiss_by_text_fallback():
            return True
        if self._dismiss_by_id_fallback():
            return True
        return self._dismiss_ocr_fallback()

    def dismiss_all(self, max_rounds: int = 5) -> int:
        """循环处理所有弹窗直到清空。返回关闭的弹窗数量。

        含无进展检测: 连续 2 轮弹窗列表不变时，切换到 OCR 兜底。
        """
        closed = 0
        prev_popup_list = ""
        stall_count = 0

        for _ in range(max_rounds):
            if self._is_app_obscured():
                if self._dismiss_system_ocr():
                    closed += 1
                    time.sleep(0.5)
                    continue
                break

            ui = self.m.check_ui()
            current_list = ui.get("popups", {}).get("list", "")

            if current_list and current_list == prev_popup_list:
                stall_count += 1
                if stall_count >= 2:
                    logger.warning("popup stall detected: %s", current_list)
                    if self._dismiss_ocr_fallback():
                        closed += 1
                        stall_count = 0
                        time.sleep(0.5)
                        continue
                    break
            else:
                stall_count = 0
            prev_popup_list = current_list

            if self._dismiss_one_from_ui(ui):
                closed += 1
                time.sleep(0.5)
                continue

            if self._dismiss_by_text_fallback():
                closed += 1
                time.sleep(0.5)
                continue

            break

        return closed

    def close_h5(self) -> None:
        """H5/WebView 弹窗三级降级关闭: ID → OCR '×' → 坐标兜底。"""
        for step in H5_CLOSE_CHAIN:
            if step["type"] == "id":
                if self.m.is_visible(id=step["value"]):
                    self.m.tap(id=step["value"])
                    return
            elif step["type"] == "ocr":
                try:
                    result = self.m.ocr_find(step["value"])
                    if result["found"]:
                        self.m.tap(point=result["point"])
                        return
                except Exception:
                    pass
            elif step["type"] == "point":
                self.m.tap(point=step["value"])
                return

    def dismiss_system(self) -> bool:
        """OCR 处理系统弹窗。"""
        return self._dismiss_system_ocr()

    # ── 内部方法 ──────────────────────────────────────────────

    @staticmethod
    def _xml_shows_obscured(xml: str) -> bool:
        """从已获取的 XML 判断 App 是否被系统弹窗遮挡。"""
        marker = "XCUIElementTypeApplication"
        idx = xml.find(marker)
        if idx == -1:
            return False
        snippet = xml[idx : idx + len(marker) + 100]
        return 'visible="false"' in snippet

    def _is_app_obscured(self) -> bool:
        """检查 App 是否被系统弹窗遮挡（独立调用版）。"""
        try:
            return self._xml_shows_obscured(self.m.source())
        except Exception:
            return False

    def _dismiss_by_rules(self) -> bool:
        """check_ui + POPUP_ACTIONS 关闭一个弹窗。"""
        ui = self.m.check_ui()
        return self._dismiss_one_from_ui(ui)

    def _dismiss_one_from_ui(self, ui: dict) -> bool:
        """从已有的 check_ui 结果中关闭一个弹窗。"""
        popups = ui.get("popups", {})
        if not popups.get("list"):
            return False
        for key, tap_arg in POPUP_ACTIONS:
            if popups.get(key):
                if "id" in tap_arg:
                    self.m.tap(id=tap_arg["id"])
                else:
                    self.m.tap(tap_arg["text"])
                logger.info("dismissed popup: %s", key)
                return True
        return False

    def _dismiss_by_text_fallback(self) -> bool:
        """文字兜底: is_visible 匹配 + tap。"""
        for text, action in TEXT_FALLBACK_ACTIONS:
            if self.m.is_visible(text):
                if "point" in action:
                    self.m.tap(point=action["point"])
                elif "text" in action:
                    self.m.tap(action["text"])
                elif "id" in action:
                    self.m.tap(id=action["id"])
                logger.info("dismissed popup (text fallback): '%s'", text)
                return True
        return False

    def _dismiss_by_id_fallback(self) -> bool:
        """ID 兜底: 直接检查已知弹窗关闭按钮 ID 并点击。"""
        for btn_id in ID_FALLBACK_ACTIONS:
            if self.m.is_visible(id=btn_id):
                self.m.tap(id=btn_id)
                logger.info("dismissed popup (ID fallback): '%s'", btn_id)
                return True
        return False

    def _dismiss_by_template(self) -> bool:
        """模板匹配兜底: 截图+模板都归一化到1x后灰度匹配（~5ms/模板）。"""
        if not TEMPLATE_CLOSE_BUTTONS:
            return False
        try:
            png = self.m.screenshot_raw()
        except Exception:
            return False
        for tmpl_name, _roi in TEMPLATE_CLOSE_BUTTONS:
            result = find_template(png, tmpl_name)
            if result["found"]:
                self.m.tap(point=result["point"])
                logger.info(
                    "dismissed popup (template): '%s' conf=%.3f",
                    tmpl_name,
                    result["confidence"],
                )
                return True
        return False

    def _dismiss_system_ocr(self) -> bool:
        """OCR 扫描系统弹窗关键词并点击。"""
        for keywords in SYSTEM_POPUP_KEYWORDS:
            for kw in keywords:
                try:
                    result = self.m.ocr_find(kw)
                    if result["found"]:
                        self.m.tap(point=result["point"])
                        logger.info("dismissed system popup (OCR): '%s'", kw)
                        time.sleep(0.5)
                        return True
                except Exception:
                    continue
        logger.warning("system popup detected but no actionable OCR match")
        return False

    def _dismiss_ocr_fallback(self) -> bool:
        """无进展时 OCR 全屏兜底: 截图识别常见关闭文字。"""
        for kw in OCR_FALLBACK_KEYWORDS:
            try:
                result = self.m.ocr_find(kw)
                if result["found"]:
                    self.m.tap(point=result["point"])
                    logger.info("dismissed popup (OCR fallback): '%s'", kw)
                    return True
            except Exception:
                continue
        return False
