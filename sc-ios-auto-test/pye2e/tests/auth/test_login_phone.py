"""手机号登录完整流程测试。

通过 maestro-runner serve API 驱动 iOS 真机，
自动获取短信验证码完成登录。
"""

import os
import time

import pytest
import requests

from lib.case_helpers import logout_from_home
from lib.popup_handler import PopupHandler
from tests.auth.conftest import ensure_login_page, tap_phone_login
from lib.platform_config import APP_ID

SMS_API = "https://fproject.immomo.com/inner/admin/why/getSmsVerifyCode"


def _login_credentials() -> tuple[str, str, str]:
    """从环境变量 / .env 读取登录凭证。"""
    phone_number = os.environ.get("TEST_PHONE", "").strip()
    password = os.environ.get("TEST_PASSWORD", "").strip()
    if not phone_number or not password:
        pytest.skip("TEST_PHONE and TEST_PASSWORD must be set in .env")
    phone_sms = os.environ.get("TEST_PHONE_SMS", "").strip()
    if not phone_sms:
        phone_sms = f"966-{phone_number}" if not phone_number.startswith("966-") else phone_number
    return phone_number, password, phone_sms


@pytest.mark.smoke
@pytest.mark.auth
@pytest.mark.order(14)
def test_phone_login(app):
    """手机号登录 - 兼容验证码和密码两条路径。"""
    phone_number, password, phone_sms = _login_credentials()
    m = app
    ensure_login_page(m)

    tap_phone_login(m)
    m.wait_for(id="login_phone_page", timeout=10000)
    m.assert_visible(id="login_phone_title")

    m.tap(id="login_phone_input")
    m.input_text(phone_number)
    m.tap(id="login_phone_next")

    if m.is_visible("选择获取验证码的方式"):
        m.tap("SMS")

    if m.is_visible("reCAPTCHA"):
        m.tap("reCAPTCHA")
        time.sleep(15)

    if m.is_visible("输入验证码"):
        time.sleep(3)
        resp = requests.get(SMS_API, params={"phone": phone_sms})
        data = resp.json()
        assert data["ec"] == 0, f"SMS API error: {data}"
        code = data["data"]["code"]
        print(f"[sms] got code: {code}")

        m.input_text(code)

        if m.is_visible("验证"):
            m.tap("验证")

    elif m.is_visible(id="password_page"):
        m.tap(id="password_input")
        m.input_text(password)
        m.tap(id="password_submit")

    m.wait_for("SoulChill", timeout=30000)
    for _ in range(10):
        ui = m.check_ui()
        if ui["page"]["name"] == "home":
            break
        time.sleep(1)
    m.report_screenshot(label="login_success")
    print("[result] login success!")

    # ── 登出 ──
    PopupHandler(m).dismiss_all()
    logout_from_home(m)
    m.wait_for(id="login_phone_button", timeout=15000)
    m.report_screenshot(label="logout_success")
    print("[result] logout success!")
