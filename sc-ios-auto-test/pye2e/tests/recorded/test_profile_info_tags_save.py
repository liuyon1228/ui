# -*- coding: utf-8 -*-

"""
@file: test_profile_info_tags_save.py
@description: 个人主页标签选择与保存测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-13
@version: 1.0
@copyright: Copyright (c) 2026

用例名称: 个人主页-信息-主态点击标签进入选择页
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料详情
    2. 打开标签选择页
    3. 选择标签并保存
    4. 返回个人资料页
预期结果: 标签选择页可进入，标签保存成功并返回
"""

import time

import pytest
from lib.platform_config import APP_ID

@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_info_tags_save(app):
    """用例名称: 个人主页-信息-主态点击标签进入选择页"""
    m = app
    m.tap(id="tab_profile")
    m.tap(point="72%,16%")
    m.tap(id="Virtuoso Planet")
    m.assert_visible(id="Soul Test")
    m.tap(point="10%,7%")  # navigation 为顶栏容器，点左上角返回
    m.wait_for(id="Virtuoso Planet", timeout=10000)
    m.tap(id="Music")
    m.assert_visible(id="Select more than 3 tags to make it easier to match with the one you like")
    m.tap(id="Game")
    m.tap(id="Save")
    m.tap(id="login back arrow")