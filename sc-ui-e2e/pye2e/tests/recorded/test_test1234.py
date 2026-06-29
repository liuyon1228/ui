"""Recorded by Case Recorder."""

import time

import pytest

APP_ID = "live.soulchill.ios"


@pytest.mark.smoke
@pytest.mark.order(50)
def test_recorded(app):
    """录制生成的测试用例。"""
    m = app
    m.tap(id="Party")
    m.tap(point="92%,8%")
    m.tap(id="Audio Streaming")
    m.tap(id="live room more btn")
    m.tap(point="86%,30%")
    m.tap(id="msg chat momtent close")
    m.tap(id="live room more btn")
    m.tap(point="89%,30%")
    m.tap(id="Me")
    m.tap(point="92%,16%")
    m.tap(id="login back arrow")