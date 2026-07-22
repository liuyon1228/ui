"""首页底部 Tab 导航冒烟测试。"""

import time

import pytest

from lib.case_helpers import _tap_tab_me
from lib.platform_config import APP_ID



def _tap_tab(m, *, tab_id: str, text: str) -> None:
    """优先 accessibility ID，文本兜底。"""
    if m.is_visible(id=tab_id):
        m.tap(id=tab_id)
    else:
        m.tap(text)


def _tap_tab_message(m) -> None:
    _tap_tab(m, tab_id="tab_message", text="消息")


@pytest.mark.smoke
@pytest.mark.order(50)
def test_homepage_tab_navigation(app):
    """切换底部 Tab：动态 → 派对 → 我 → 消息。"""
    m = app

    _tap_tab(m, tab_id="tab_feed", text="动态")
    time.sleep(1)

    _tap_tab(m, tab_id="tab_live", text="派对")
    time.sleep(1)

    _tap_tab_me(m)
    time.sleep(1)

    _tap_tab_message(m)
    time.sleep(1)
    if m.is_visible(id="msg_page"):
        m.assert_visible(id="msg_page")
    else:
        m.wait_for("消息", timeout=10000)
