"""auth 领域 conftest — 提供登录相关辅助函数。"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from lib.case_helpers import logout_from_home, _LOGGED_IN_PAGES
from lib.maestro import MaestroError
from lib.popup_handler import PopupHandler


def _is_login_page(m) -> bool:
    """登录页判定：当前包 WDA 常无法命中 login_* id，用 SoulChill + 非已登录页兜底。"""
    if m.is_visible(id="login_phone_button") or m.is_visible(id="login_apple_button"):
        return True
    if not m.is_visible("SoulChill"):
        return False
    if m.is_visible(id="home_page") or m.is_visible(id="soul_test_page"):
        return False
    try:
        page = m.check_ui()["page"]["name"]
        if page in _LOGGED_IN_PAGES:
            return False
        if page == "login_page":
            return True
    except Exception:
        pass
    # SoulChill 可见且不在首页/做题页 → 登录落地页（与截图一致）
    return True


def ensure_login_page(m, *, timeout: int = 20000) -> None:
    """确保在登录页（如果已登录则退出）。"""
    if _is_login_page(m):
        return

    ui = m.check_ui()
    page = ui["page"]["name"]
    if page in _LOGGED_IN_PAGES:
        logout_from_home(m)
    elif page != "login_page":
        PopupHandler(m).dismiss_all()

    if _is_login_page(m):
        return

    deadline = time.time() + timeout / 1000
    while time.time() < deadline:
        if _is_login_page(m):
            return
        time.sleep(1)

    if not _is_login_page(m):
        raise MaestroError(
            "ensure_login_page: not on login page "
            "(expected Sign in with Apple / login_apple_button)"
        )


def tap_phone_login(m) -> None:
    """进入手机号登录页（优先 accessibility id，失败则点底部手机图标区域）。"""
    if m.is_visible(id="login_phone_button"):
        m.tap(id="login_phone_button")
        return
    # SoulChill 登录页底部三个圆形入口：Facebook | Phone | More
    m.tap(point="50%,78%")

