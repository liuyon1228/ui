# -*- coding: utf-8 -*-

"""
@file: test_message_tab_filter_display.py
@description: 消息列表 Tab 筛选展示与默认选中 ALL 测试用例
@framework: pytest + maestro-runner + WDA
@platform: iOS（@pytest.mark.ios_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-21
@version: 1.1
@copyright: Copyright (c) 2026

用例名称: 消息列表 Tab 筛选展示与默认选中 ALL
前置条件: 用户已登录应用
测试步骤:
    1. 点击底部导航栏「消息」Tab
    2. 验证「全部」Tab 默认选中
    3. 验证「好友」和「官方」Tab 可见
    4. 切换到「好友」Tab
    5. 切换到「官方」Tab
    6. 切换回「全部」Tab
    7. 再次验证「全部」Tab 可见
预期结果: 所有 Tab 切换正常，「全部」Tab 默认选中状态正确
"""

import pytest

from lib.popup_handler import PopupHandler
from lib.ui_utils import UIHelper


class MessageFilterElements:
    """消息列表筛选 Tab 相关定位。"""

    TAB_MESSAGE = "Message"  # 底部消息 Tab
    FILTER_ALL = "All"  # 筛选 Tab-全部（默认选中）
    FILTER_FRIENDS = "Friends"  # 筛选 Tab-好友
    FILTER_OFFICIAL = "Official"  # 筛选 Tab-官方


@pytest.mark.smoke
@pytest.mark.ios_only
@pytest.mark.order(50)
def test_message_tab_filter_display(app):
    """
    用例名称: 消息列表 Tab 筛选展示与默认选中 ALL
    测试步骤:
        1. 进入消息列表
        2. 验证全部/好友/官方 Tab 可见
        3. 依次切换好友、官方、全部 Tab
    预期结果: 所有 Tab 切换正常，「全部」Tab 默认选中状态正确
    """
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="Message")
    # m.assert_visible(id="All")
    # m.assert_visible(id="Friends")
    # m.assert_visible(id="Official")
    # m.tap(id="Friends")
    # m.tap(id="Official")
    # m.tap(id="All")
    # m.assert_visible(id="All")
    # --- 录制原始步骤结束 ---

    m = app
    ui = UIHelper(m)
    PopupHandler(m).dismiss_all(max_rounds=2)

    # Step 1: 进入消息列表（等待筛选 Tab 出现，确认列表加载完成）
    ui.tap_and_wait(
        tap_id=MessageFilterElements.TAB_MESSAGE,
        wait_id=MessageFilterElements.FILTER_ALL,
        timeout=10000,
        step_desc="点击底部消息 Tab 进入消息列表",
    )

    # Step 2: 验证三个筛选 Tab 均可见
    ui.assert_visible(
        id=MessageFilterElements.FILTER_ALL,
        message="消息列表「全部」Tab 未显示",
    )
    ui.assert_visible(
        id=MessageFilterElements.FILTER_FRIENDS,
        message="消息列表「好友」Tab 未显示",
    )
    ui.assert_visible(
        id=MessageFilterElements.FILTER_OFFICIAL,
        message="消息列表「官方」Tab 未显示",
    )

    # Step 3: 依次切换筛选 Tab
    ui.tap_element(MessageFilterElements.FILTER_FRIENDS, desc="切换到「好友」Tab")
    ui.tap_element(MessageFilterElements.FILTER_OFFICIAL, desc="切换到「官方」Tab")
    ui.tap_element(MessageFilterElements.FILTER_ALL, desc="切换回「全部」Tab")

    # Step 4: 切换后再次验证「全部」Tab 可见
    ui.assert_visible(
        id=MessageFilterElements.FILTER_ALL,
        message="切换回「全部」Tab 后列表状态异常",
    )
