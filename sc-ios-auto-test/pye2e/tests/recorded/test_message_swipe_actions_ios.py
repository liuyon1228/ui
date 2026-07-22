# -*- coding: utf-8 -*-

"""
@file: test_message_swipe_actions_ios.py
@description: iOS 左滑置顶/取消置顶消息与官方标识展示测试用例
@framework: pytest + maestro-runner + WDA
@platform: iOS（@pytest.mark.ios_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-21
@version: 1.2
@copyright: Copyright (c) 2026

用例名称: iOS左滑，置顶/取消置顶消息，官方标识正常展示
前置条件: 用户已登录应用
测试步骤:
    1. 进入消息列表
    2. 左滑会话并点击「置顶」
    3. 再次左滑并点击「取消置顶」
    4. 验证官方标识正常展示
预期结果: 置顶与取消置顶操作成功，官方标识展示正常
"""

import pytest

from lib.popup_handler import PopupHandler
from lib.ui_utils import UIHelper


class MessageSwipeElements:
    """消息列表左滑操作相关定位。"""

    TAB_MESSAGE = "Message"  # 底部消息 Tab
    LIST_TAB_ALL = "All"  # 消息列表筛选 Tab（列表加载完成标志）
    STICKY_ON_TOP = "Sticky on top"  # 左滑操作-置顶
    REMOVE_FROM_TOP = "Remove from top"  # 左滑操作-取消置顶
    OFFICIAL_BADGE = "Official"  # 官方标识

    # 坐标仅在无稳定 id 时使用（百分比）；在第一个会话行（y=20%）上左滑
    SWIPE_PIN_START = "74%,20%"  # 置顶左滑起点
    SWIPE_PIN_END = "59%,20%"
    SWIPE_UNPIN_START = "76%,20%"  # 取消置顶左滑起点
    SWIPE_UNPIN_END = "64%,20%"


@pytest.mark.smoke
@pytest.mark.ios_only
@pytest.mark.order(50)
def test_message_swipe_actions_ios(app):
    """
    用例名称: iOS左滑，置顶/取消置顶消息，官方标识正常展示
    测试步骤:
        1. 进入消息列表
        2. 左滑会话并置顶
        3. 再次左滑并取消置顶
        4. 验证官方标识
    预期结果: 置顶与取消置顶操作成功，官方标识展示正常
    """
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="Message")
    # m.swipe(start="74%,20%", end="59%,20%", duration=500)
    # m.wait_for(id="Sticky on top", timeout=10000)
    # m.assert_visible(id="Sticky on top")
    # m.tap(id="Sticky on top")
    # m.swipe(start="76%,20%", end="64%,20%", duration=500)
    # m.wait_for(id="Remove from top", timeout=10000)
    # m.tap(id="Remove from top")
    # m.wait_for(id="Official", timeout=10000)
    # m.assert_visible(id="Official")
    # --- 录制原始步骤结束 ---

    m = app
    ui = UIHelper(m)
    PopupHandler(m).dismiss_all(max_rounds=2)

    # Step 1: 进入消息列表（等待筛选 Tab 出现，确认列表加载完成）
    ui.tap_and_wait(
        tap_id=MessageSwipeElements.TAB_MESSAGE,
        wait_id=MessageSwipeElements.LIST_TAB_ALL,
        timeout=10000,
        step_desc="点击底部消息 Tab 进入消息列表",
    )

    # Step 2: 左滑第一个会话并置顶
    ui.swipe(
        MessageSwipeElements.SWIPE_PIN_START,
        MessageSwipeElements.SWIPE_PIN_END,
        duration=500,
        desc="左滑第一个会话呼出操作按钮",
    )
    ui.wait_for_element(
        id=MessageSwipeElements.STICKY_ON_TOP,
        timeout=10000,
        message="左滑后置顶按钮未展示",
    )
    ui.tap_element(MessageSwipeElements.STICKY_ON_TOP, desc="点击置顶")

    # Step 3: 再次左滑并取消置顶
    ui.swipe(
        MessageSwipeElements.SWIPE_UNPIN_START,
        MessageSwipeElements.SWIPE_UNPIN_END,
        duration=500,
        desc="左滑已置顶会话呼出操作按钮",
    )
    ui.wait_for_element(
        id=MessageSwipeElements.REMOVE_FROM_TOP,
        timeout=10000,
        message="左滑后取消置顶按钮未展示",
    )
    ui.tap_element(MessageSwipeElements.REMOVE_FROM_TOP, desc="点击取消置顶")

    # Step 4: 验证官方标识展示
    ui.wait_for_element(
        id=MessageSwipeElements.OFFICIAL_BADGE,
        timeout=10000,
        message="消息列表官方标识未展示",
    )
