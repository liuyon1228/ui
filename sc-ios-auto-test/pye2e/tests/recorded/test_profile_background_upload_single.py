# -*- coding: utf-8 -*-

"""
@file: test_profile_background_upload_single.py
@description: 个人资料页背景图单次上传与保存测试用例
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: liuyong
@editor: liuyong
@last_modified: 2026-07-13
@version: 1.0
@copyright: Copyright (c) 2026

用例名称: 个人资料页-背景：编辑页单次上传一张图片并保存回到资料页
前置条件: 用户已登录应用
测试步骤:
    1. 进入个人资料页并打开背景编辑
    2. 处理满格/弹窗后点击添加上传
    3. 从相册选择图片并确认
    4. 保存并返回个人资料页
预期结果: 背景图上传并保存成功，返回后资料页正常展示
"""

import pytest

from lib.popup_handler import PopupHandler


# 3x2 网格各缩略图右下角删除 X 的近似坐标（满 6 张时需先删一张）
_DELETE_X_POINTS = (
    "93%,56%",  # 第 6 格（右下）
    "60%,56%",  # 第 5 格
    "27%,56%",  # 第 4 格
    "93%,33%",  # 第 3 格
    "60%,33%",  # 第 2 格
)


def _add_button_visible(m, popup_handler: PopupHandler) -> bool:
    popup_handler.dismiss_one()
    return m.is_visible(id="profile edit background add", timeout=2000)


def _ensure_background_add_visible(m) -> None:
    """背景满 6 张时不显示「+」，需滑动查找或删一张腾出空位。"""
    popup = PopupHandler(m)

    if _add_button_visible(m, popup):
        return

    for direction in ("RIGHT", "LEFT"):
        for _ in range(2):
            m.swipe(direction=direction)
            if _add_button_visible(m, popup):
                return

    for point in _DELETE_X_POINTS:
        m.tap(point=point)
        if m.is_visible(id="OK", timeout=1500):
            m.tap(id="OK")
        if m.is_visible(text="Delete", timeout=1000):
            m.tap(text="Delete")
        popup.dismiss_all(max_rounds=2)
        if _add_button_visible(m, popup):
            return

    popup.dismiss_all(max_rounds=3)
    if not m.is_visible(id="profile edit background add", timeout=5000):
        raise AssertionError(
            "背景编辑页未找到上传入口 profile edit background add"
            "（可能已满 6 张且删除未生效，或被弹窗遮挡）"
        )

@pytest.mark.smoke
@pytest.mark.order(50)
def test_profile_background_upload_single(app):
    """个人资料页-背景：编辑页单次上传一张图片并保存回到资料页。"""
    # --- 录制原始步骤（保留备查，勿删）---
    # m.tap(id="tab_profile")
    # m.tap(point="64%,12%")
    # m.tap(point="14%,22%")
    # m.assert_visible(id="Edit Background")
    # if not m.is_visible(id="profile edit background add"):
    #     m.swipe(direction="LEFT")
    # m.tap(id="profile edit background add")
    # m.tap(point="29%,13%")
    # m.tap(id="OK")
    # m.assert_visible(id="Save")
    # m.tap(id="Save")
    # if m.is_visible(id="Save"):
    #     m.tap(id="Save")
    # m.assert_visible(id="profile_avatar")
    # --- 录制原始步骤结束 ---

    m = app
    m.tap(id="tab_profile")
    m.tap(point="64%,12%")
    m.tap(point="14%,22%")
    m.wait_for(id="Edit Background", timeout=10000)
    PopupHandler(m).dismiss_all(max_rounds=3)

    _ensure_background_add_visible(m)
    m.tap(id="profile edit background add")
    m.tap(point="29%,13%")
    m.tap(id="OK")
    m.assert_visible(id="Save")

    m.tap(id="Save")
    if m.is_visible(id="Save", timeout=8000):
        m.tap(id="Save")

    if not m.is_visible(id="profile_avatar", timeout=3000):
        for back_id in ("login back arrow", "status nav back dark", "setup return arrow icon"):
            if m.is_visible(id=back_id, timeout=1000):
                m.tap(id=back_id)
                break
    m.wait_for(id="profile_avatar", timeout=15000)