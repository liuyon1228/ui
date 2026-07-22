# -*- coding: utf-8 -*-

"""
@file: test_message_gift_panel_display.py
@description: 私聊页送礼按钮与礼物面板展示测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-21
@version: 1.1
@copyright: Copyright (c) 2026

用例名称: 私聊页底部展示送礼按钮；礼物面板与背包礼物展示正常
前置条件: 用户已登录应用
测试步骤:
    1. 进入消息列表并打开私聊会话
    2. 验证底部送礼按钮可见
    3. 打开礼物面板
    4. 验证热门礼物与背包入口可见
    5. 关闭礼物面板并返回
预期结果: 送礼入口与礼物面板、背包礼物展示正常
"""

import pytest

from lib.popup_handler import PopupHandler
from lib.ui_utils import UIHelper


class MessageGiftElements:
    """消息列表 / 私聊页礼物面板相关定位。"""

    TAB_MESSAGE = "Message"  # 底部消息 Tab
    LIST_TAB_ALL = "All"  # 消息列表筛选 Tab（列表加载完成标志）
    GIFT_ICON = "chat input gift icon"  # 私聊页底部送礼按钮
    GIFT_TAB_POPULAR = "Popular"  # 礼物面板-热门 Tab
    GIFT_BACKPACK = "gift backpack icon"  # 礼物面板-背包入口
    BACK_ARROW = "setup return arrow icon"  # 详情页返回按钮

    # 坐标仅在无稳定 id 时使用（百分比）
    FIRST_CHAT_POINT = "50%,20%"  # 列表第一个会话（行中部，避开左侧头像与右侧时间区）
    PANEL_CLOSE_POINT = "7%,8%"  # 礼物面板外部空白区（点击关闭面板）


@pytest.mark.smoke
@pytest.mark.order(50)
def test_message_gift_panel_display(app):
    """
    用例名称: 私聊页底部展示送礼按钮；礼物面板与背包礼物展示正常
    测试步骤:
        1. 进入消息列表并打开私聊会话
        2. 验证送礼按钮并打开礼物面板
        3. 验证热门礼物与背包入口
        4. 关闭面板并返回消息列表
    预期结果: 送礼入口与礼物面板、背包礼物展示正常
    """
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="Message")
    # m.tap(point="49%,20%")
    # m.assert_visible(id="chat input gift icon")
    # m.tap(id="chat input gift icon")
    # m.assert_visible(id="Popular")
    # m.assert_visible(id="gift backpack icon")
    # m.tap(point="7%,8%")
    # m.tap(id="setup return arrow icon")
    # --- 录制原始步骤结束 ---

    m = app
    ui = UIHelper(m)
    PopupHandler(m).dismiss_all(max_rounds=2)

    # Step 1: 进入消息列表（等待筛选 Tab 出现，确认列表加载完成）
    ui.tap_and_wait(
        tap_id=MessageGiftElements.TAB_MESSAGE,
        wait_id=MessageGiftElements.LIST_TAB_ALL,
        timeout=10000,
        step_desc="点击底部消息 Tab 进入消息列表",
    )

    # Step 2: 打开第一个会话（等待底部送礼按钮，确认私聊页加载完成）
    ui.tap_and_wait(
        tap_point=MessageGiftElements.FIRST_CHAT_POINT,
        wait_id=MessageGiftElements.GIFT_ICON,
        timeout=10000,
        step_desc="点击列表第一个会话进入私聊页",
    )
    ui.assert_visible(
        id=MessageGiftElements.GIFT_ICON,
        message="私聊页底部送礼按钮未显示",
    )

    # Step 3: 打开礼物面板（等待热门 Tab 出现）
    ui.tap_and_wait(
        tap_id=MessageGiftElements.GIFT_ICON,
        wait_id=MessageGiftElements.GIFT_TAB_POPULAR,
        timeout=10000,
        step_desc="点击送礼按钮打开礼物面板",
    )
    ui.assert_visible(
        id=MessageGiftElements.GIFT_TAB_POPULAR,
        message="礼物面板热门 Tab 未显示",
    )
    ui.assert_visible(
        id=MessageGiftElements.GIFT_BACKPACK,
        message="礼物面板背包入口未显示",
    )

    # Step 4: 关闭礼物面板（点面板外空白区，等待底部送礼按钮恢复可见）
    ui.tap_and_wait(
        tap_point=MessageGiftElements.PANEL_CLOSE_POINT,
        wait_id=MessageGiftElements.GIFT_ICON,
        timeout=10000,
        step_desc="点击面板外空白区关闭礼物面板",
    )

    # Step 5: 返回消息列表（等待筛选 Tab 确认已回到列表页）
    ui.tap_and_wait(
        tap_id=MessageGiftElements.BACK_ARROW,
        wait_id=MessageGiftElements.LIST_TAB_ALL,
        timeout=10000,
        step_desc="点击返回按钮回到消息列表",
    )
