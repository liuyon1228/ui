"""Recorded by Case Recorder."""

import time

import pytest
from lib.platform_config import APP_ID



@pytest.mark.smoke
@pytest.mark.order(50)
def test_recorded(app):
    """录制生成的测试用例。"""
    m = app
    m.tap(id="tab_home")
    m.tap(id="tab_live")
    m.tap(id="live_list_create_btn")
    m.tap(id="live_room_guide_voice_room")
    m.tap(id="加入游戏")
    time.sleep(60)
    m.tap(id="room_exit_btn")
    m.tap(id="live_exit_at_once")