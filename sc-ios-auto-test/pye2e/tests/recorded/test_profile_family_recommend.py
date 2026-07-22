# -*- coding: utf-8 -*-

"""
@file: test_profile_family_recommend.py
@description: 个人主页-家族 未加入家族时进入推荐列表测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-15
@version: 1.0
@copyright: Copyright (c) 2026

用例名称: 个人主页-家族 未加入家族时进入推荐列表
前置条件: 用户已登录应用
测试步骤:
    1. 点击 id="tab_profile"
    2. 点击坐标 65%,17%
    3. 滑动手势
    4. 点击 id="No joined family"
    5. 验证可见 id="Create a family"
    6. 点击 id="status nav back"
    7. 点击 id="login back arrow"
预期结果: TODO: 补充预期结果
"""

import time

import pytest
from lib.platform_config import APP_ID


@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_family_recommend(app):
    """用例名称: 个人主页-家族 未加入家族时进入推荐列表"""
    m = app
    m.tap(id="tab_profile")
    m.tap(point="65%,17%")
    m.swipe(start="54%,75%", end="57%,43%", duration=500)
    m.tap(id="No joined family")
    m.assert_visible(id="Create a family")
    m.tap(id="status nav back")
    m.tap(id="login back arrow")