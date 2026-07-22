# -*- coding: utf-8 -*-

"""
@file: test_profile_credit_score_records.py
@description: 个人资料页信誉分入口与记录页测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-14
@version: 1.1
@copyright: Copyright (c) 2026

用例名称: 个人资料页-信誉分
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料页
    2. 打开个人资料详情并进入信誉分页面
    3. 查看信誉分详情与封禁记录
    4. 返回并查看记录入口
预期结果: 信誉分详情页展示正常，可查看记录并返回
"""

import pytest

from lib.popup_handler import PopupHandler
from lib.ui_utils import UIHelper


class ProfileCreditElements:
    """个人资料 / 信誉分相关定位。"""

    TAB_PROFILE = "tab_profile"
    CREDIT_SCORE_TITLE = "Credit score details"
    BAN_STATUS = "The account has been banned.1Hour"
    RECORD_VIEW = "View"

    # 坐标仅在无稳定 id 时使用（百分比）
    PROFILE_HEADER_POINT = "70%,17%"  # 进入个人资料详情
    CREDIT_ENTRY_POINT = "68%,8%"  # 信誉分入口（备选坐标）
    CLOSE_OR_NEXT_POINT = "90%,8%"  # 关闭提示 / 进入记录区
    BACK_POINT = "6%,8%"  # 返回


@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_credit_score_records(app):
    """
    用例名称: 个人资料页-信誉分
    测试步骤:
        1. 进入个人资料页
        2. 打开信誉分入口
        3. 查看信誉分详情与记录
        4. 返回资料页
    预期结果: 信誉分详情页展示正常，可查看记录并返回
    """
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="tab_profile")
    # m.tap(point="70%,17%")
    # m.tap(point="68%,8%")
    # m.assert_visible(id="Credit score details")
    # m.tap(point="90%,8%")
    # m.assert_visible(id="The account has been banned.1Hour")
    # m.tap(point="6%,8%")
    # m.tap(id="View", index=0)
    # --- 录制原始步骤结束 ---

    m = app
    ui = UIHelper(m)
    PopupHandler(m).dismiss_all(max_rounds=2)

    # Step 1: 进入个人资料 Tab
    ui.tap_element(ProfileCreditElements.TAB_PROFILE, desc="点击底部个人资料 Tab")

    # Step 2: 进入资料详情 → 信誉分入口
    ui.tap_point(
        ProfileCreditElements.PROFILE_HEADER_POINT,
        desc="点击个人资料头部进入详情页",
    )
    ui.tap_point(
        ProfileCreditElements.CREDIT_ENTRY_POINT,
        desc="点击信誉分入口（坐标备选）",
    )
    ui.wait_for_element(
        id=ProfileCreditElements.CREDIT_SCORE_TITLE,
        timeout=10000,
        message="信誉分详情页未正确加载",
    )

    # Step 3: 查看封禁状态 / 记录
    ui.tap_point(
        ProfileCreditElements.CLOSE_OR_NEXT_POINT,
        desc="关闭提示或进入记录区域",
    )
    ui.assert_visible(
        id=ProfileCreditElements.BAN_STATUS,
        message="账号封禁状态信息未显示",
    )

    # Step 4: 返回并查看记录入口
    ui.tap_point(ProfileCreditElements.BACK_POINT, desc="点击返回")
    ui.tap_element(
        ProfileCreditElements.RECORD_VIEW,
        index=0,
        desc="点击 View 跳转到任务页面",
    )
