"""Recorded by Case Recorder."""

import time

import pytest
from lib.platform_config import APP_ID



@pytest.mark.smoke
@pytest.mark.order(50)
def test_recorded(app):
    """录制生成的测试用例。"""
    m = app
    m.tap(id="tab_live")
    m.tap(id="live_list_create_btn")
    m.tap(id="live_room_guide_voice_room")
    m.tap(id="room_exit_btn")
    m.tap(id="live_exit_at_once")
    time.sleep(1)
    if m.is_visible(id="仍然退出"):
        m.tap(id="仍然退出")