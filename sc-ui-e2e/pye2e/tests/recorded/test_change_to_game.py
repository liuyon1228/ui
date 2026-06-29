"""Recorded by Case Recorder."""

import time

import pytest

APP_ID = "live.soulchill.ios"


@pytest.mark.smoke
@pytest.mark.order(50)
def test_recorded(app):
    """录制生成的测试用例。"""
    m = app
    m.tap(id="tab_live")
    m.tap(id="live_list_create_btn")
    m.tap(id="live_room_guide_voice_room")
    m.tap(id="live room mode setting")
    m.tap(id="live_room_mode_game")
    m.tap(id="8ball")
    m.tap(id="发起游戏")
    time.sleep(7)
    m.tap(id="room_exit_btn")
    m.tap(id="live_exit_at_once")
    m.tap(id="确认")