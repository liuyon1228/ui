# -*- coding: utf-8 -*-

"""
@file: test_profile_tab_tags_dialog.py
@description: profile tab下查看【个性签名】测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-14
@version: 1.0
@copyright: Copyright (c) 2026

用例名称: profile tab下查看【个性签名】
前置条件: 用户已登录应用
测试步骤:
    1. 点击 id="tab_profile"
    2. 点击坐标 68%,17%
    3. 验证可见 id="Virtuoso Planet"
    4. 验证可见 id="Music"
    5. 点击 id="Virtuoso Planet"
    6. 验证可见 id="Soul Test"
    7. 点击 id="navigation"
    8. 点击 id="Music"
    9. 验证可见 id="Select more than 3 tags to make it easier to match with the one you like"
    10. 点击 id="setup return arrow icon"
    11. 点击 id="setup return arrow icon"
预期结果: TODO: 补充预期结果
"""

import time

import pytest
from lib.platform_config import APP_ID


@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_tab_tags_dialog(app):
    """用例名称: profile tab下查看【个性签名】"""
    m = app
    m.tap(id="tab_profile")
    m.tap(point="68%,17%")
    m.assert_visible(id="Virtuoso Planet")
    m.assert_visible(id="Music")
    m.tap(id="Virtuoso Planet")
    m.assert_visible(id="Soul Test")
    m.tap(point="10%,7%")  # navigation 为顶栏容器，点左上角返回
    m.tap(id="Music")
    m.assert_visible(id="Select more than 3 tags to make it easier to match with the one you like")
    m.tap(id="setup return arrow icon")
    m.tap(id="setup return arrow icon")
