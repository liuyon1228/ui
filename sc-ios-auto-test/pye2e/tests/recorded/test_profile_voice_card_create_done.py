# -*- coding: utf-8 -*-

"""
@file: test_profile_voice_card_create_done.py
@description: 个人主页声音名片录制与创建测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-20
@version: 1.2
@copyright: Copyright (c) 2026

用例名称: 个人主页-声音名片-声音名片点击录制进入录制页
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料详情页
    2. 空态：Voice card → Record now；已有名片：打开 → 编辑 → Re-record
    3. 完成录制并创建
    4. 验证可播放后返回
预期结果: 可进入录制页并完成创建，声音名片可播放
"""

import re
import time

import pytest

from lib.hierarchy import collect_elements
from lib.popup_handler import PopupHandler

PROFILE_HEADER_TAP = "64%,12%"

# 产品文案：Click to record, at least 10s；短于 10s 会 toast 且无法 Created
_MIN_RECORD_SECONDS = 10
_RECORD_TIMEOUT_SEC = 30


def _parse_ui_duration_seconds(text: str) -> int | None:
    """解析录制页大号计时（如 0S / 10S），忽略说明文案里的 at least 10s。"""
    raw = (text or "").strip()
    if not raw:
        return None
    # 仅匹配独立时长文案，避免命中 “at least 10s”
    if re.fullmatch(r"\d+\s*[Ss]", raw):
        return int(re.match(r"(\d+)", raw).group(1))
    return None


def _wait_min_voice_recording(
    m,
    *,
    min_seconds: int = _MIN_RECORD_SECONDS,
    timeout_sec: int = _RECORD_TIMEOUT_SEC,
) -> None:
    """等录制开始后，等到界面计时 >= min_seconds 再停（不以墙钟代替计时）。"""
    m.wait_for(id="voice record bg start ing", timeout=10000)
    deadline = time.monotonic() + timeout_sec
    saw_progress = False
    while time.monotonic() < deadline:
        for elem in collect_elements(m.source()):
            for raw in (elem.name, elem.label, elem.value):
                secs = _parse_ui_duration_seconds(raw or "")
                if secs is None:
                    continue
                if secs >= 1:
                    saw_progress = True
                if secs >= min_seconds:
                    return
        time.sleep(0.4)
    if not saw_progress:
        raise AssertionError(
            "录制计时未走动（仍接近 0S），请检查麦克风权限或录制是否真正开始"
        )
    raise AssertionError(
        f"声音录制未在 {timeout_sec}s 内达到最短 {min_seconds}s（界面计时）"
    )


def _enter_profile_detail(m) -> None:
    """个人中心 → 个人资料详情页。"""
    PopupHandler(m).dismiss_all(max_rounds=2)
    if not m.is_visible(id="login back arrow", timeout=1500):
        if m.is_visible(id="tab_profile", timeout=1500):
            m.tap(id="tab_profile")
        m.tap(point=PROFILE_HEADER_TAP)
    m.wait_for(id="login back arrow", timeout=10000)
    m.wait_for(id="UID:", timeout=10000)


def _find_existing_voice_duration_id(m) -> str | None:
    """资料页已有名片时，时长文案形如 11S。"""
    for elem in collect_elements(m.source()):
        if not elem.visible:
            continue
        name = (elem.name or elem.label or "").strip()
        if re.fullmatch(r"\d+\s*[Ss]", name):
            return name
    return None


def _tap_sheet_action(m, action: str) -> None:
    """底部 sheet 里 StaticText 常 visible=false，按坐标点行中心。"""
    elems = collect_elements(m.source())
    max_w = max((e.x + e.width for e in elems), default=414) or 414
    max_h = max((e.y + e.height for e in elems), default=896) or 896
    for e in elems:
        label = (e.name or e.label or "").strip()
        if label != action:
            continue
        cy = (e.y + e.height / 2) / max_h * 100
        m.tap(point=f"50%,{cy:.1f}%")
        return
    raise AssertionError(f"声音名片编辑菜单未找到「{action}」")


def _ensure_ready_to_record(m) -> None:
    """进入可点 Record now / 直接录制的状态（兼容空态与已有名片）。"""
    if m.is_visible(id="voice record bg start", timeout=1500):
        return
    if m.is_visible(id="Record now", timeout=2000):
        return

    if m.is_visible(id="Voice card", timeout=2000):
        m.tap(id="Voice card")
        m.wait_for(id="Record now", timeout=10000)
        return

    duration_id = _find_existing_voice_duration_id(m)
    if not duration_id:
        # 入口可能在下方，上滑再找一次
        for _ in range(2):
            m.swipe(direction="UP")
            if m.is_visible(id="Voice card", timeout=1500):
                m.tap(id="Voice card")
                m.wait_for(id="Record now", timeout=10000)
                return
            duration_id = _find_existing_voice_duration_id(m)
            if duration_id:
                break
    if not duration_id:
        raise AssertionError("资料页未找到 Voice card 入口或已有语音时长（如 11S）")

    m.tap(id=duration_id)
    m.wait_for(id="voice nav edit", timeout=10000)
    m.tap(id="voice nav edit")
    # Re-record 优先；失败则 Delete 后再走空态 Record now
    try:
        _tap_sheet_action(m, "Re-record")
    except AssertionError:
        _tap_sheet_action(m, "Delete")

    if m.is_visible(id="voice record bg start", timeout=3000):
        return
    if m.is_visible(id="Record now", timeout=5000):
        return
    if m.is_visible(id="Voice card", timeout=3000):
        m.tap(id="Voice card")
        m.wait_for(id="Record now", timeout=10000)
        return
    raise AssertionError("重新录制/删除后未进入 Record now 或录制页")


def _start_and_finish_recording(m) -> None:
    if m.is_visible(id="Record now", timeout=2000):
        m.tap(id="Record now")
    m.wait_for(id="voice record bg start", timeout=10000)
    m.tap(id="voice record bg start")
    _wait_min_voice_recording(m)
    m.tap(id="voice record bg start ing")
    m.wait_for(id="Created", timeout=10000)
    m.tap(id="Created")
    m.wait_for(id="Click to play", timeout=15000)
    m.assert_visible(id="Click to play")


@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_voice_card_create_done(app):
    """用例名称: 个人主页-声音名片-声音名片点击录制进入录制页"""
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="tab_profile")
    # m.tap(point="67%,17%")
    # m.tap(id="Voice card")
    # m.tap(id="Record now")
    # m.tap(id="voice record bg start")
    # time.sleep(15)
    # m.tap(id="voice record bg start ing")
    # m.tap(id="Created")
    # m.assert_visible(id="Click to play")
    # m.tap(id="login back arrow")
    # m.tap(point="83%,43%")
    # m.tap(id="voice nav edit")
    # m.tap(point="18%,86%")
    # m.tap(id="login back arrow")
    # --- 录制原始步骤结束 ---

    m = app
    _enter_profile_detail(m)
    _ensure_ready_to_record(m)
    _start_and_finish_recording(m)

    m.tap(id="login back arrow")
    m.wait_for(id="UID:", timeout=10000)
    # 回到资料详情后应能看到新名片时长或可再次进入播放页
    duration_id = _find_existing_voice_duration_id(m)
    if duration_id:
        m.tap(id=duration_id)
        m.wait_for(id="Click to play", timeout=10000)
        m.assert_visible(id="Click to play")
        m.tap(id="login back arrow")
    m.wait_for(id="login back arrow", timeout=5000)
    m.tap(id="login back arrow")
