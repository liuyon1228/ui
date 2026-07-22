# -*- coding: utf-8 -*-

"""
@file: test_profile_content_tabs_display.py
@description: 个人资料页 Profile/关系/动态 Tab 展示与滑动测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-20
@version: 1.1
@copyright: Copyright (c) 2026

用例名称: 个人资料页-profile tab-Profile/关系/动态 tab 展示与滑动
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料页内容区
    2. 验证 Profile、Relationship、Moments Tab 可见
    3. 切换关系与动态 Tab
    4. 滑动动态区域
    5. 返回上一页
预期结果: 各 Tab 展示与切换正常，动态区域可滑动
"""

import pytest

from lib.hierarchy import collect_elements


def _tap_moments_tab(m) -> None:
    """点击 Moments Tab，兼容「Moments」与「Moments · N」文案。"""
    for elem in collect_elements(m.source()):
        if not elem.visible:
            continue
        name = (elem.name or elem.label or "").strip()
        if name == "Moments" or name.startswith("Moments"):
            m.tap(id=name)
            return
    # CONTAINS 匹配：可点到 Moments · N
    m.tap(id="Moments")


@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_content_tabs_display(app):
    """用例名称: 个人资料页-profile tab-Profile/关系/动态 tab 展示与滑动"""
    m = app
    m.tap(id="tab_profile")
    m.tap(point="68%,17%")
    m.assert_visible(id="Profile")
    m.assert_visible(id="Relationship")
    m.assert_visible(id="Moments")
    m.tap(id="Relationship")
    _tap_moments_tab(m)
    m.swipe(start="28%,81%", end="92%,80%", duration=500)
    m.tap(id="login back arrow")
