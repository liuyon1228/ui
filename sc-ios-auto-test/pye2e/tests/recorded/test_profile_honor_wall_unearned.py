# -*- coding: utf-8 -*-

"""
@file: test_profile_honor_wall_unearned.py
@description: 个人资料页-荣誉称号  荣誉墙页面展示未获得的称号测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-20
@version: 1.1
@copyright: Copyright (c) 2026

用例名称: 个人资料页-荣誉称号  荣誉墙页面展示未获得的称号
前置条件: 用户已登录应用
测试步骤:
    1. 点击 id="tab_profile"
    2. 点击坐标 68%,16%
    3. 点击坐标 47%,36%
    4. 验证可见 id="Wall of Honor"
    5. 点击 id="status nav back"
    6. 点击 id="login back arrow"
预期结果: 可进入荣誉墙并正常返回
"""

import pytest


@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_honor_wall_unearned(app):
    """用例名称: 个人资料页-荣誉称号  荣誉墙页面展示未获得的称号"""
    m = app
    m.tap(id="tab_profile")
    m.tap(point="68%,16%")
    m.tap(point="47%,36%")
    m.wait_for(id="Wall of Honor", timeout=10000)
    m.assert_visible(id="Wall of Honor")
    m.tap(id="status nav back")
    m.tap(id="login back arrow")
