# -*- coding: utf-8 -*-

"""
@file: test_message_detail_long_press_menu.py
@description: 消息详情页长按菜单与引用/删除测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-21
@version: 1.1
@copyright: Copyright (c) 2026

用例名称: 长按展示复制/删除/引用菜单+引用消息+删除聊天记录
前置条件: 用户已登录应用
测试步骤:
    1. 进入消息详情并发送测试消息
    2. 长按消息并选择引用
    3. 发送引用回复
    4. 长按消息并删除聊天记录
    5. 返回消息列表
预期结果: 长按菜单展示正常，引用与删除流程可完成
"""

import pytest

from lib.popup_handler import PopupHandler
from lib.ui_utils import UIHelper


class MessageMenuElements:
    """消息列表 / 详情页消息菜单相关定位。"""

    TAB_MESSAGE = "Message"  # 底部消息 Tab
    LIST_TAB_ALL = "All"  # 消息列表筛选 Tab（列表加载完成标志）
    INPUT_PLACEHOLDER = "Say something..."  # 详情页输入框占位（详情加载完成标志）
    SEND_BTN = "Send"  # 发送按钮
    MENU_QUOTE = "Quote"  # 消息菜单-引用
    MENU_DELETE = "Delete"  # 消息菜单-删除
    BACK_ARROW = "setup return arrow icon"  # 详情页返回按钮

    # 坐标仅在无稳定 id 时使用（百分比）
    FIRST_CHAT_POINT = "50%,20%"  # 列表第一个会话（行中部，避开左侧头像与右侧时间区）
    MESSAGE_AREA_POINT = "50%,40%"  # 消息区域空白处（收起键盘）
    MENU_SWIPE_START_1 = "91%,56%"  # 第一条消息气泡上滑出菜单起点
    MENU_SWIPE_END_1 = "83%,56%"
    MENU_SWIPE_START_2 = "88%,63%"  # 引用回复气泡上滑出菜单起点
    MENU_SWIPE_END_2 = "80%,63%"


@pytest.mark.smoke
@pytest.mark.order(50)
def test_message_detail_long_press_menu(app):
    """
    用例名称: 长按展示复制/删除/引用菜单+引用消息+删除聊天记录
    测试步骤:
        1. 进入消息详情并发送测试消息
        2. 呼出消息菜单并引用回复
        3. 呼出消息菜单并删除聊天记录
        4. 返回消息列表
    预期结果: 菜单展示正常，引用与删除流程可完成
    """
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="Message")
    # m.tap(point="54%,20%")
    # m.tap(id="Say something...")
    # m.input_text("test")
    # m.tap(id="Send")
    # m.tap(point="50%,40%")
    # m.swipe(start="91%,56%", end="83%,56%", duration=800)
    # m.tap(id="Quote")
    # m.input_text(" test1")
    # m.tap(id="Send")
    # m.tap(point="50%,40%")
    # m.swipe(start="88%,63%", end="80%,63%", duration=800)
    # m.tap(id="Delete")
    # m.tap(id="setup return arrow icon")
    # --- 录制原始步骤结束 ---

    m = app
    ui = UIHelper(m)
    PopupHandler(m).dismiss_all(max_rounds=2)

    # Step 1: 进入消息列表（等待筛选 Tab 出现，确认列表加载完成）
    ui.tap_and_wait(
        tap_id=MessageMenuElements.TAB_MESSAGE,
        wait_id=MessageMenuElements.LIST_TAB_ALL,
        timeout=10000,
        step_desc="点击底部消息 Tab 进入消息列表",
    )

    # Step 2: 打开第一个会话（等待输入框占位，确认详情页加载完成）
    ui.tap_and_wait(
        tap_point=MessageMenuElements.FIRST_CHAT_POINT,
        wait_id=MessageMenuElements.INPUT_PLACEHOLDER,
        timeout=10000,
        step_desc="点击列表第一个会话进入详情页",
    )

    # Step 3: 发送测试消息
    ui.tap_element(
        MessageMenuElements.INPUT_PLACEHOLDER,
        desc="点击输入框唤起键盘",
    )
    m.input_text("test")
    ui.tap_element(MessageMenuElements.SEND_BTN, desc="发送测试消息")
    ui.tap_point(
        MessageMenuElements.MESSAGE_AREA_POINT,
        desc="点击消息区域收起键盘",
    )

    # Step 4: 呼出消息菜单并引用（等待 Quote 出现再点击）
    ui.swipe(
        MessageMenuElements.MENU_SWIPE_START_1,
        MessageMenuElements.MENU_SWIPE_END_1,
        duration=800,
        desc="在消息气泡上左滑呼出操作菜单",
    )
    ui.wait_for_element(
        id=MessageMenuElements.MENU_QUOTE,
        timeout=10000,
        message="消息操作菜单未展示（缺少引用按钮）",
    )
    ui.tap_element(MessageMenuElements.MENU_QUOTE, desc="点击引用")

    # Step 5: 发送引用回复
    m.input_text(" test1")
    ui.tap_element(MessageMenuElements.SEND_BTN, desc="发送引用回复")
    ui.tap_point(
        MessageMenuElements.MESSAGE_AREA_POINT,
        desc="点击消息区域收起键盘",
    )

    # Step 6: 呼出消息菜单并删除（等待 Delete 出现再点击）
    ui.swipe(
        MessageMenuElements.MENU_SWIPE_START_2,
        MessageMenuElements.MENU_SWIPE_END_2,
        duration=800,
        desc="在引用回复气泡上左滑呼出操作菜单",
    )
    ui.wait_for_element(
        id=MessageMenuElements.MENU_DELETE,
        timeout=10000,
        message="消息操作菜单未展示（缺少删除按钮）",
    )
    ui.tap_element(MessageMenuElements.MENU_DELETE, desc="点击删除聊天记录")

    # Step 7: 返回消息列表（等待筛选 Tab 确认已回到列表页）
    ui.tap_and_wait(
        tap_id=MessageMenuElements.BACK_ARROW,
        wait_id=MessageMenuElements.LIST_TAB_ALL,
        timeout=10000,
        step_desc="点击返回按钮回到消息列表",
    )
