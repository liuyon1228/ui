"""Recorded by Case Recorder."""

import time

import pytest
import requests
from lib.platform_config import APP_ID

SMS_API = "https://fproject.immomo.com/inner/admin/why/getSmsVerifyCode"


def _get_sms_code(phone: str, retries: int = 3) -> str:
    for i in range(retries):
        time.sleep(1 if i == 0 else 3)
        try:
            resp = requests.get(SMS_API, params={"phone": phone}, timeout=10)
            data = resp.json()
            if data.get("ec") == 0 and data.get("data", {}).get("code"):
                return data["data"]["code"]
        except Exception:
            pass
    pytest.fail("Failed to get SMS code")


@pytest.mark.smoke
@pytest.mark.order(50)
def test_recorded(m):
    """录制生成的测试用例。"""

    m.stop_app(APP_ID)
    m.launch_app(APP_ID)
    m.wait_for("SoulChill", timeout=15000)

    m.tap(id="login_phone_button")
    m.input_text("987321654")
    m.tap(id="login_phone_next")
    m.tap(id="SMS")
    # 录制时的验证码: 715149 -> 替换为自动获取
    code = _get_sms_code("966-987321654")
    m.input_text(code)
    time.sleep(2)
    m.tap("验证")
    m.tap(id="register_info_skip")
    m.tap(id="register_finish_skip")
    m.tap(id="soul_test_choice_0", index="0")
    m.tap(id="soul_test_choice_0", index="0")
    m.tap(id="soul_test_choice_0", index="0")
    m.tap(id="soul_test_choice_0")
    m.tap(id="soul_test_go_home")
    m.tap(id="h5_popup_close_btn")
    m.tap(id="tabbar_me")
    m.tap(id="settings_button")
    m.tap("注销账号")
    time.sleep(10)
    m.tap("立即注销")
    m.wait_for("确认注销", timeout=10000)
    m.tap("确认注销")
    m.wait_for("OK", timeout=5000)
    m.tap("OK")