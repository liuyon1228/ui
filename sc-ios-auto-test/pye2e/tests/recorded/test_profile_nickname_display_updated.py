# -*- coding: utf-8 -*-

"""
@file: test_profile_nickname_display_updated.py
@description: 个人主页昵称修改与展示更新测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-13
@version: 1.0
@copyright: Copyright (c) 2026

用例名称: 个人主页-昵称：修改展示更新；成功修改后恢复原昵称供下次使用
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料页并打开昵称编辑
    2. 读取原昵称并生成测试昵称
    3. 保存并验证展示更新
    4. 恢复原昵称（若未触发 7 天限制）
预期结果: 昵称修改后展示更新；成功修改后尽量恢复原昵称
备注:
    可选环境变量 PROFILE_ORIGINAL_NICKNAME / PROFILE_NICKNAME_SUFFIX
    昵称 7 天内仅可修改一次；遇限制时自动 skip 或跳过恢复
"""

import logging
import os
import unicodedata

import pytest

from lib.popup_handler import PopupHandler

logger = logging.getLogger(__name__)

NICKNAME_SUFFIX = os.getenv("PROFILE_NICKNAME_SUFFIX", "test")
FALLBACK_ORIGINAL = os.getenv("PROFILE_ORIGINAL_NICKNAME", "")
MAX_NICKNAME_LEN = 20
EDIT_ICON_ID = "header name edit icon"
PROFILE_HEADER_TAP = "58%,17%"
RATE_LIMIT_HINTS = ("7 days", "once within", "modified once", "只能修改")


def _strip_bidi(text: str) -> str:
    return "".join(c for c in text if unicodedata.category(c) != "Cf").strip()


def _normalize_base_nickname(name: str) -> str:
    clean = _strip_bidi(name)
    if clean.endswith(NICKNAME_SUFFIX) and len(clean) > len(NICKNAME_SUFFIX):
        return clean[: -len(NICKNAME_SUFFIX)]
    return clean


def _build_test_nickname(base: str) -> str:
    room = MAX_NICKNAME_LEN - len(NICKNAME_SUFFIX)
    return base[:room] + NICKNAME_SUFFIX


def _dismiss_popups(m) -> None:
    PopupHandler(m).dismiss_all(max_rounds=2)


def _has_rate_limit(m) -> bool:
    for hint in RATE_LIMIT_HINTS:
        if m.is_visible(text=hint, timeout=800):
            return True
    return False


def _ensure_on_profile_header(m) -> None:
    """已在资料页时不重复点 tab，避免弹窗遮挡导致 tab_profile 超时。"""
    _dismiss_popups(m)
    if m.is_visible(id=EDIT_ICON_ID, timeout=2000):
        return
    if m.is_visible(id="tab_profile", timeout=1500):
        m.tap(id="tab_profile")
    if not m.is_visible(id=EDIT_ICON_ID, timeout=2000):
        m.tap(point=PROFILE_HEADER_TAP)
    m.wait_for(id=EDIT_ICON_ID, timeout=10000)


def _open_nickname_editor(m) -> None:
    m.tap(id=EDIT_ICON_ID)


def _close_nickname_editor(m) -> None:
    if m.is_visible(text="Cancel", timeout=1000):
        m.tap(text="Cancel", optional=True)
    elif m.is_visible(id="login back arrow", timeout=1000):
        m.tap(id="login back arrow", optional=True)


def _read_editor_nickname(m) -> str:
    from lib.hierarchy import collect_elements

    for elem in collect_elements(m.source()):
        if not elem.visible:
            continue
        if "TextField" in elem.type or "TextView" in elem.type:
            value = _strip_bidi(elem.value or elem.label or "")
            if value:
                return value
    return ""


def _apply_nickname(m, nickname: str) -> bool:
    """提交昵称；返回 False 表示命中 7 天修改限制。"""
    m.erase_text(characters=50)
    m.input_text(nickname)
    m.tap(id="Save")
    if _has_rate_limit(m):
        _dismiss_popups(m)
        return False
    m.wait_for(id=EDIT_ICON_ID, timeout=10000)
    return True


def _nickname_visible(m, expected: str) -> bool:
    """仅用 text / id 断言，避免 OCR 拖慢并触发弹窗重试。"""
    if m.is_visible(text=expected, timeout=3000):
        return True
    return m.is_visible(id=expected, timeout=2000)


def _assert_nickname_on_profile(m, expected: str) -> None:
    if not _nickname_visible(m, expected):
        raise AssertionError(f"昵称未展示为 {expected!r}")
    m.assert_visible(id=EDIT_ICON_ID)


def _try_restore_nickname(m, base_nickname: str) -> None:
    """恢复原名；遇 7 天限制时只告警不抛错，避免 teardown 拖垮用例。"""
    if not base_nickname:
        return
    _ensure_on_profile_header(m)
    _open_nickname_editor(m)
    current = _read_editor_nickname(m)
    if _strip_bidi(current) == _strip_bidi(base_nickname):
        _close_nickname_editor(m)
        return
    if not _apply_nickname(m, base_nickname):
        logger.warning(
            "恢复昵称跳过：服务端 7 天修改次数限制，当前昵称=%r，请手动改回 %r",
            current,
            base_nickname,
        )
        _close_nickname_editor(m)
        return
    _assert_nickname_on_profile(m, base_nickname)

@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_nickname_display_updated(app):
    """个人主页-昵称：修改展示更新；成功修改后恢复原昵称供下次使用。"""
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="tab_profile")
    # m.tap(point="58%,17%")
    # m.wait_for(id="header name edit icon", timeout=10000)
    # m.tap(id="header name edit icon")
    # m.erase_text(characters=50)
    # m.input_text("test")
    # m.tap(id="Save")
    # m.wait_for(id="header name edit icon", timeout=10000)
    # --- 录制原始步骤结束 ---

    m = app
    base_nickname: str | None = None
    modified = False

    try:
        _ensure_on_profile_header(m)
        _open_nickname_editor(m)

        raw = _read_editor_nickname(m) or _strip_bidi(FALLBACK_ORIGINAL)
        assert raw, (
            "无法读取原昵称；请设置 PROFILE_ORIGINAL_NICKNAME="
            "例如 把mmmmo‬i（不含 test 后缀）"
        )

        base_nickname = _normalize_base_nickname(raw)
        target_nickname = _build_test_nickname(base_nickname)

        if _strip_bidi(raw) == target_nickname:
            # 已是 test 后缀（含上次残留）：只校验展示，不重复提交 Save
            _close_nickname_editor(m)
            _assert_nickname_on_profile(m, target_nickname)
            if base_nickname and _strip_bidi(raw) != base_nickname:
                _try_restore_nickname(m, base_nickname)
            else:
                logger.info("昵称已是测试态 %r，跳过修改以节省改名次数", target_nickname)
            return

        if not _apply_nickname(m, target_nickname):
            pytest.skip("昵称 7 天内仅可修改一次，跳过本用例")

        modified = True
        _assert_nickname_on_profile(m, target_nickname)
    finally:
        if modified and base_nickname:
            _try_restore_nickname(m, base_nickname)