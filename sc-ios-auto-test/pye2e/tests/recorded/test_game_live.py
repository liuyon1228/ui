"""游戏直播房间进入与退出测试。"""

import time

import pytest
from lib.platform_config import APP_ID



@pytest.mark.smoke
@pytest.mark.order(50)
def test_recorded(app):
    """进入语音房等待后退出，验证回到派对列表。"""
    m = app
    m.tap(id="tab_live")
    m.tap(id="live_list_create_btn")
    m.tap(id="live_room_guide_voice_room")
    time.sleep(50)
    m.tap(id="room_exit_btn")
    m.tap(id="live_exit_at_once")
    m.wait_for(id="live_list_create_btn", timeout=15000)