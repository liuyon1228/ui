"""auth 领域 conftest — 提供登录相关辅助函数。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from lib.case_helpers import logout_from_home, _LOGGED_IN_PAGES
from lib.popup_handler import PopupHandler


def ensure_login_page(m):
    """确保在登录页（如果已登录则退出）。"""
    if m.is_visible(id="login_phone_button"):
        return

    PopupHandler(m).dismiss_all()

    ui = m.check_ui()
    page = ui["page"]["name"]
    if page in _LOGGED_IN_PAGES:
        logout_from_home(m)
        m.wait_for(id="login_phone_button", timeout=15000)
        return

    m.wait_for(id="login_phone_button", timeout=15000)
