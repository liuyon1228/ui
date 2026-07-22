# -*- coding: utf-8 -*-

"""
@file: test_profile_info_wealth_navigate.py
@description: 个人主页财富/魅力等级页导航测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-13
@version: 1.0
@copyright: Copyright (c) 2026

用例名称: 个人主页-信息：点击财富/魅力等级进入等级页并能返回
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料详情页
    2. 滑动至等级入口区域
    3. 点击财富等级并验证页面
    4. 返回后点击魅力等级并验证页面
    5. 返回个人资料页
预期结果: 财富与魅力等级页均可进入并正常返回
"""

import pytest

from lib.popup_handler import PopupHandler

PROFILE_HEADER_TAP = "64%,12%"
WEALTH_TAP = "24%,82%"
POPULAR_TAP = "54%,82%"
LEVEL_BACK_TAP = "10%,7%"


def _enter_profile_detail(m) -> None:
    """个人中心 → 个人资料详情页。"""
    PopupHandler(m).dismiss_all(max_rounds=2)
    if not m.is_visible(id="login back arrow", timeout=1500):
        if m.is_visible(id="tab_profile", timeout=1500):
            m.tap(id="tab_profile")
        m.tap(point=PROFILE_HEADER_TAP)
    m.wait_for(id="login back arrow", timeout=10000)


def _ensure_my_level_visible(m) -> None:
    """My level 行在首屏偏下，未露出时上滑。"""
    if m.is_visible(text="Wealth", timeout=2000):
        return
    for _ in range(3):
        m.swipe(direction="UP")
        if m.is_visible(text="Wealth", timeout=1500):
            return
    raise AssertionError("个人资料页未找到 Wealth / Popular 等级入口")


def _back_from_level_page(m) -> None:
    """等级页左上角返回（navigation 容器需点左侧区域）。"""
    m.tap(point=LEVEL_BACK_TAP)
    m.wait_for(text="Wealth", timeout=10000)

@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_info_wealth_navigate(app):
    """个人主页-信息：点击财富/魅力等级进入等级页并能返回。"""
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="tab_profile")
    # m.tap(point="64%,12%")
    # m.tap(point="24%,82%")
    # m.assert_visible(text="Wealth Level")
    # m.tap(point="10%,7%")
    # m.tap(point="54%,82%")
    # m.assert_visible(text="Charm Level")
    # m.tap(point="10%,7%")
    # m.tap(id="login back arrow")
    # --- 录制原始步骤结束 ---

    m = app
    _enter_profile_detail(m)
    _ensure_my_level_visible(m)

    m.tap(point=WEALTH_TAP)
    m.assert_visible(text="Wealth Level")
    _back_from_level_page(m)

    m.tap(point=POPULAR_TAP)
    m.assert_visible(text="Charm Level")
    _back_from_level_page(m)

    if m.is_visible(id="login back arrow", timeout=1000):
        m.tap(id="login back arrow")