# -*- coding: utf-8 -*-

"""
@file: test_message_detail_header_display.py
@description: 消息详情页顶部展示与设置面板测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-21
@version: 1.2
@copyright: Copyright (c) 2026

用例名称: 消息详情页顶部展示
前置条件: 用户已登录应用
测试步骤:
    1. 进入消息列表并打开会话详情
    2. 验证备注与设置按钮可见
    3. 点击备注与设置按钮
    4. 验证设置面板可关闭
    5. 返回消息列表
预期结果: 详情页顶部元素展示正常，设置面板可打开并关闭，可正常返回
"""

import pytest

from lib.popup_handler import PopupHandler
from lib.ui_utils import UIHelper


class MessageDetailElements:
    """消息列表 / 详情页顶部相关定位。"""

    TAB_MESSAGE = "Message"  # 底部消息 Tab
    LIST_TAB_ALL = "All"  # 消息列表筛选 Tab（列表加载完成标志）
    REMARK_TITLE = "chat title remark white"  # 详情页顶部备注标题
    SETTING_BTN = "chat nav setting white"  # 详情页顶部设置按钮
    SETTING_CANCEL = "Cancel"  # 设置面板取消按钮
    BACK_ARROW = "setup return arrow icon"  # 详情页返回按钮

    # 坐标仅在无稳定 id 时使用（百分比）
    FIRST_CHAT_POINT = "50%,20%"  # 列表第一个会话（行中部，避开左侧头像与右侧时间区）


@pytest.mark.smoke
@pytest.mark.order(50)
def test_message_detail_header_display(app):
    """
    用例名称: 消息详情页顶部展示
    测试步骤:
        1. 进入消息列表并打开会话详情
        2. 验证备注与设置按钮可见
        3. 打开设置面板并取消
        4. 返回消息列表
    预期结果: 详情页顶部元素展示正常，设置面板可打开并关闭，可正常返回
    """
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="Message")
    # m.tap(point="38%,20%")
    # m.assert_visible(id="chat title remark white")
    # m.assert_visible(id="chat nav setting white")
    # m.tap(id="chat title remark white")
    # m.tap(id="chat nav setting white")
    # m.wait_for(id="Cancel", timeout=10000)
    # m.assert_visible(id="Cancel")
    # m.tap(id="Cancel")
    # m.assert_visible(id="chat nav setting white")
    # m.tap(id="setup return arrow icon")
    # m.assert_visible(id="Message")
    # --- 录制原始步骤结束 ---

    m = app
    ui = UIHelper(m)
    PopupHandler(m).dismiss_all(max_rounds=2)

    # Step 1: 进入消息列表（等待筛选 Tab 出现，确认列表加载完成）
    ui.tap_and_wait(
        tap_id=MessageDetailElements.TAB_MESSAGE,
        wait_id=MessageDetailElements.LIST_TAB_ALL,
        timeout=10000,
        step_desc="点击底部消息 Tab 进入消息列表",
    )

    # Step 2: 打开第一个会话（点行中部，等待详情页顶部设置按钮出现）
    ui.tap_and_wait(
        tap_point=MessageDetailElements.FIRST_CHAT_POINT,
        wait_id=MessageDetailElements.SETTING_BTN,
        timeout=10000,
        step_desc="点击列表第一个会话进入详情页",
    )

    # Step 3: 验证详情页顶部元素
    ui.assert_visible(
        id=MessageDetailElements.REMARK_TITLE,
        message="详情页顶部备注标题未显示",
    )
    ui.assert_visible(
        id=MessageDetailElements.SETTING_BTN,
        message="详情页顶部设置按钮未显示",
    )

    # Step 4: 点击备注标题（验证可点击，不跳转）
    ui.tap_element(
        MessageDetailElements.REMARK_TITLE,
        desc="点击顶部备注标题",
    )

    # Step 5: 打开设置面板并取消
    ui.tap_and_wait(
        tap_id=MessageDetailElements.SETTING_BTN,
        wait_id=MessageDetailElements.SETTING_CANCEL,
        timeout=10000,
        step_desc="点击设置按钮打开设置面板",
    )
    ui.tap_and_wait(
        tap_id=MessageDetailElements.SETTING_CANCEL,
        wait_id=MessageDetailElements.SETTING_BTN,
        timeout=10000,
        step_desc="点击取消关闭设置面板",
    )

    # Step 6: 返回消息列表（等待筛选 Tab 确认已回到列表页）
    ui.tap_and_wait(
        tap_id=MessageDetailElements.BACK_ARROW,
        wait_id=MessageDetailElements.LIST_TAB_ALL,
        timeout=10000,
        step_desc="点击返回按钮回到消息列表",
    )
