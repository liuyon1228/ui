"""录制生成：开播语音房 → 关闭弹窗 → 退出房间。

验证 SDK 内置自动弹窗处理在直播房间内的效果。
弹窗可能出现也可能不出现，用 is_visible 条件检测而非硬等待。
"""

import time

import pytest
from lib.platform_config import APP_ID



@pytest.mark.smoke
@pytest.mark.order(50)
def test_live_recorded(app):
    """开播语音房 → 关弹窗 → 退出。"""
    m = app

    m.tap(id="tab_live")
    m.tap(id="live_list_create_btn")
    m.tap(id="live_room_guide_voice_room")
    time.sleep(3)

    if m.is_visible(id="dynamic post tag close ic"):
        m.tap(id="dynamic post tag close ic")

    time.sleep(2)

    if m.is_visible(id="close discount gift pop"):
        m.tap(id="close discount gift pop")

    time.sleep(3)

    m.report_screenshot(label="in_room")

    m.tap(id="room_exit_btn")
    time.sleep(1)
    m.tap(id="live_exit_at_once")
    m.report_screenshot(label="live_exit_done")
