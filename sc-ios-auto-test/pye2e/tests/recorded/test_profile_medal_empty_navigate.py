# -*- coding: utf-8 -*-

"""
@file: test_profile_medal_empty_navigate.py
@description: 个人主页勋章空态与荣誉列表导航测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-14
@version: 1.2
@copyright: Copyright (c) 2026

用例名称: 个人主页-勋章-点击尚未获得区域；跳转到荣誉列表
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料页
    2. 滑动至勋章区域并点击「尚未获得」
    3. 验证荣誉列表页
    4. 返回并清理弹窗/浮层后回到资料页
预期结果: 可跳转荣誉列表页，返回流程正常
"""

import pytest

from lib.popup_handler import PopupHandler
from lib.ui_utils import UIHelper


class ProfileMedalElements:
    """个人资料 / 勋章 / 荣誉列表相关定位。"""

    TAB_PROFILE = "tab_profile"
    NOT_YET_OBTAINED = "Not yet obtained"
    HONOR = "Honor"
    HONOR_SECTION = "Champion League Medals"
    BACK_ARROW = "login back arrow"
    CLOSE_XINYUFEN = "header xinyufen delebtn"

    # 坐标仅在无稳定 id 时使用（百分比）
    PROFILE_HEADER_POINT = "69%,17%"  # 进入个人资料详情
    # StaticText 点击不稳定，优先点入口右侧（含 >）区域
    MEDAL_ENTRY_POINT = "85%,66%"
    DISMISS_OVERLAY_POINT = "43%,74%"  # 关闭浮层/遮罩

    MEDAL_SWIPE_START = "69%,63%"  # 上滑露出勋章空态
    MEDAL_SWIPE_END = "72%,38%"
    CLEANUP_SWIPE_START = "84%,76%"  # 横向滑动清理浮层
    CLEANUP_SWIPE_END = "56%,75%"


def _open_honor_list(ui: UIHelper) -> None:
    """打开荣誉列表：坐标优先，未进入则回退 id 点击。"""
    ui.wait_for_element(
        id=ProfileMedalElements.NOT_YET_OBTAINED,
        timeout=8000,
        message="未看到勋章空态入口「尚未获得」",
    )
    ui.tap_point(
        ProfileMedalElements.MEDAL_ENTRY_POINT,
        desc="点击勋章「尚未获得」入口（坐标）",
    )
    if ui.element_exists(id=ProfileMedalElements.HONOR, timeout=3000):
        return
    if ui.element_exists(id=ProfileMedalElements.NOT_YET_OBTAINED, timeout=1000):
        ui.tap_element(
            ProfileMedalElements.NOT_YET_OBTAINED,
            desc="回退：通过 id 点击「尚未获得」",
        )


@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_medal_empty_navigate(app):
    """
    用例名称: 个人主页-勋章-点击尚未获得区域；跳转到荣誉列表
    测试步骤:
        1. 进入个人资料页
        2. 滑动至勋章区域并点击「尚未获得」
        3. 验证荣誉列表页
        4. 返回并清理弹窗/浮层后回到资料页
    预期结果: 可跳转荣誉列表页，返回流程正常
    """
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="tab_profile")
    # m.tap(point="69%,17%")
    # m.swipe(start="69%,63%", end="72%,38%", duration=500)
    # m.tap(id="Not yet obtained")
    # m.assert_visible(id="Honor")
    # m.tap(id="login back arrow")
    # m.tap(point="43%,74%")
    # m.tap(id="header xinyufen delebtn")
    # m.swipe(start="84%,76%", end="56%,75%", duration=500)
    # m.tap(id="login back arrow")
    # --- 录制原始步骤结束 ---

    m = app
    ui = UIHelper(m)
    PopupHandler(m).dismiss_all(max_rounds=2)

    # Step 1: 进入个人资料 Tab → 详情
    ui.tap_element(ProfileMedalElements.TAB_PROFILE, desc="点击底部个人资料 Tab")
    ui.tap_point(
        ProfileMedalElements.PROFILE_HEADER_POINT,
        desc="点击个人资料头部进入详情页",
    )

    # Step 2: 滑动至勋章空态并进入荣誉列表
    ui.swipe(
        ProfileMedalElements.MEDAL_SWIPE_START,
        ProfileMedalElements.MEDAL_SWIPE_END,
        duration=500,
        desc="上滑至勋章区域",
    )
    _open_honor_list(ui)

    # Step 3: 验证荣誉页
    ui.wait_for_element(
        id=ProfileMedalElements.HONOR,
        timeout=12000,
        message="荣誉列表页未正确加载（未出现 Honor）",
    )
    ui.assert_visible(
        id=ProfileMedalElements.HONOR,
        message="荣誉列表标题未显示",
    )
    if ui.element_exists(id=ProfileMedalElements.HONOR_SECTION, timeout=2000):
        ui.assert_visible(
            id=ProfileMedalElements.HONOR_SECTION,
            message="荣誉列表分区未显示",
        )

    # Step 4: 返回并清理浮层，再退出详情
    ui.tap_element(ProfileMedalElements.BACK_ARROW, desc="从荣誉列表返回")
    ui.tap_point(
        ProfileMedalElements.DISMISS_OVERLAY_POINT,
        desc="点击关闭遮罩/浮层",
    )
    if ui.element_exists(id=ProfileMedalElements.CLOSE_XINYUFEN, timeout=1500):
        ui.tap_element(
            ProfileMedalElements.CLOSE_XINYUFEN,
            desc="关闭信誉分相关关闭按钮浮层",
        )
    ui.swipe(
        ProfileMedalElements.CLEANUP_SWIPE_START,
        ProfileMedalElements.CLEANUP_SWIPE_END,
        duration=500,
        desc="横向滑动清理浮层",
    )
    ui.tap_element(ProfileMedalElements.BACK_ARROW, desc="返回个人资料页")
