# -*- coding: utf-8 -*-

"""
@file: test_profile_edit_progress_display.py
@description: 个人资料页编辑进度与编辑入口测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-20
@version: 1.1
@copyright: Copyright (c) 2026

用例名称: 个人资料页-顶部-编辑个人资料
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料页并验证头像、UID
    2. 点击顶部编辑入口
    3. 验证资料完整度入口并进入编辑页
    4. 返回首页
预期结果: 可进入编辑页并正常返回（不绑定具体昵称/UID/完整度百分比）
"""

import re

import pytest

from lib.hierarchy import collect_elements


def _tap_completeness_entry(m) -> None:
    """点击资料完整度百分比入口（如 80%、100%），不绑定具体数值。"""
    for elem in collect_elements(m.source()):
        if not elem.visible:
            continue
        for candidate in (elem.name, elem.label, elem.value):
            if candidate and re.fullmatch(r"\d+%", candidate.strip()):
                m.tap(id=candidate)
                return
    raise AssertionError("未找到资料完整度百分比入口（如 80%、100%）")


@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_edit_progress_display(app):
    """用例名称: 个人资料页-顶部-编辑个人资料"""
    m = app
    m.tap(id="tab_profile")
    m.assert_visible(id="profile_avatar")
    # CONTAINS：匹配任意「UID: xxxxx」
    m.wait_for(id="UID:", timeout=10000)
    m.assert_visible(id="UID:")
    m.tap(point="61%,17%")
    m.wait_for(id="UID:", timeout=10000)
    m.assert_visible(id="UID:")
    m.assert_visible(id="Couple")
    _tap_completeness_entry(m)
    m.wait_for(id="Edit Profile", timeout=10000)
    m.assert_visible(id="Edit Profile")
    m.tap(id="setup return arrow icon")
    m.tap(id="login back arrow")
    m.tap(id="tab_home")
