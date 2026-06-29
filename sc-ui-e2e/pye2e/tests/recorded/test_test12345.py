"""Recorded by Case Recorder."""

import time

import pytest

APP_ID = "live.soulchill.ios"


@pytest.mark.smoke
@pytest.mark.order(50)
def test_recorded(app):
    """录制生成的测试用例。"""
    m = app
    time.sleep(5)
    m.tap("星球")
    time.sleep(5)
    time.sleep(5)