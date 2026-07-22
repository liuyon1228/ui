"""Recorded by Case Recorder."""

import time

import pytest
from lib.platform_config import APP_ID



@pytest.mark.smoke
@pytest.mark.order(50)
def test_recorded(app):
    """录制生成的测试用例。"""
    m = app
    m.tap(id="我")
    m.tap(point="92%,18%")
    m.tap(point="29%,60%")
    m.tap(id="login back arrow")
    m.tap(id="派对")
    m.assert_visible(id="派对")
    m.tap(point="92%,8%")
    m.assert_visible(id="No.1")
    m.tap(id="dynamic post tag close ic")
    m.assert_visible(id="dynamic post tag close ic")
    m.assert_visible(id="live_exit_at_once")
    m.assert_visible(id="退出")
    m.tap(id="live_exit_at_once")
    m.assert_visible(id="My Rooms")
    m.assert_visible(id="PK")
    m.assert_visible(id="派对")