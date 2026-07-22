# -*- coding: utf-8 -*-

"""
@file: test_profile_avatar_custom_upload.py
@description: 个人资料页更换系统头像并保存测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-20
@version: 1.1
@copyright: Copyright (c) 2026

用例名称: 个人资料页-头像 -更换其他系统头像，点击保存按钮
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料页并打开头像编辑
    2. 选择系统头像并确认
    3. 保存头像设置
    4. 完成裁剪/确认流程并返回资料页
预期结果: 系统头像更换成功并保存，资料页展示更新后的头像
"""

import pytest


@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_avatar_custom_upload(app):
    """用例名称: 个人资料页-头像 -更换其他系统头像，点击保存按钮"""
    m = app
    m.tap(id="tab_profile")
    m.tap(point="64%,13%")
    m.tap(point="50%,16%")
    m.assert_visible(id="Cancel")
    m.tap(point="29%,73%")
    m.tap(point="28%,12%")
    m.tap(id="OK")
    m.wait_for(id="Save", timeout=15000)
    m.tap(id="Save")
    m.tap(point="49%,18%")
    m.tap(point="32%,80%")
    m.assert_visible(id="Set Avatar")
    m.tap(point="39%,46%")
    m.tap(id="Save")
    m.tap(point="50%,17%")
    m.tap(point="28%,87%")
    m.tap(id="Done")
    m.tap(id="login back arrow")
