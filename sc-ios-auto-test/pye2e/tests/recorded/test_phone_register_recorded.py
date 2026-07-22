"""手机号注册全流程（基于 Case Recorder 录制初稿补充完善）。

录制的原始操作序列：
  login_phone_button → login_phone_input → input "987321654"
  → login_phone_next → SMS → [验证码] → register_gender_female
  → register_birthday_label → birthday_picker_date x2 → birthday_picker_save
  → register_info_continue → soul_test_choice_0 x4 → soul_test_go_home
  → h5_popup_close_btn → tab_profile → settings_button → 注销账号
  → 立即注销 → 确认注销 → OK
"""

import time

import pytest
import requests

from lib.case_helpers import (
    APP_ID,
    CaseLogger,
    check_timeout,
    handle_all_popups,
    _tap_tab_me,
    _tap_settings,
)

PHONE = "966-987321654"
PHONE_NUMBER = "987321654"
SMS_API = "https://fproject.immomo.com/inner/admin/why/getSmsVerifyCode"

_logger = CaseLogger("test_phone_register.log")
_log = _logger.log


@pytest.mark.smoke
@pytest.mark.auth
@pytest.mark.order(15)
def test_phone_register_recorded(m):
    """手机号注册 + 做题 + 进首页 + 注销账号。"""
    t0 = time.time()
    _logger.init()

    # ── 状态隔离 ──
    m.stop_app(APP_ID)
    m.launch_app(APP_ID)
    m.wait_for("SoulChill", timeout=15000)
    m.report_screenshot(label="launched")

    # ── A: 手机号注册 ──
    _log("A", "tap login_phone_button", t0)
    m.tap(id="login_phone_button")
    m.tap(id="login_phone_input")
    m.input_text(PHONE_NUMBER)
    m.tap(id="login_phone_next")

    if m.is_visible("选择获取验证码的方式"):
        _log("A", "select SMS", t0)
        m.tap("SMS")
    elif m.is_visible(id="SMS"):
        m.tap(id="SMS")

    if m.is_visible("reCAPTCHA"):
        _log("A", "reCAPTCHA detected", t0)
        m.tap("reCAPTCHA")
        time.sleep(15)  # reCAPTCHA 需要人工或等待

    # SMS 验证码（重试 3 次，首次 1s、后续 3s）
    if m.is_visible("输入验证码"):
        code = None
        for attempt in range(3):
            wait = 1 if attempt == 0 else 3
            time.sleep(wait)
            _log("A", f"fetching SMS code (attempt {attempt + 1})", t0)
            try:
                resp = requests.get(SMS_API, params={"phone": PHONE}, timeout=10)
                data = resp.json()
                if data.get("ec") == 0 and data.get("data", {}).get("code"):
                    code = data["data"]["code"]
                    _log("A", f"got code: {code}", t0)
                    break
                _log("A", f"SMS API returned: {data}", t0)
            except Exception as e:
                _log("A", f"SMS API error: {e}", t0)

        if not code:
            m.report_screenshot(label="A_sms_failed")
            pytest.fail("Failed to get SMS code after 3 attempts")

        m.input_text(code)
        time.sleep(2)
        m.tap("验证")

    # 等待离开登录页
    for i in range(15):
        check_timeout(t0, "A:post_sms")
        if not m.is_visible(id="login_phone_button"):
            _log("A", f"round {i}: left login page", t0)
            break
        time.sleep(2)
    m.report_screenshot(label="A_done")

    # ── B: 注册信息 ──
    _log("B", "register info", t0)
    if m.is_visible(id="register_gender_female"):
        m.tap(id="register_gender_female")

    if m.is_visible(id="register_birthday_label"):
        m.tap(id="register_birthday_label")
        if m.is_visible(id="birthday_picker_date"):
            m.tap(id="birthday_picker_date")
            m.tap(id="birthday_picker_date")
        if m.is_visible(id="birthday_picker_save"):
            m.tap(id="birthday_picker_save")
    elif m.is_visible(id="register_birthday"):
        m.tap(id="register_birthday")
        if m.is_visible(id="birthday_picker_save"):
            m.tap(id="birthday_picker_save")

    if m.is_visible(id="register_info_continue"):
        m.tap(id="register_info_continue")
    elif m.is_visible("跳过"):
        m.tap("跳过")
    m.report_screenshot(label="B_done")

    # ── C: 做题 ──
    _log("C", "soul test", t0)
    for q in range(8):
        check_timeout(t0, "C:quiz")
        if m.is_visible(id="soul_test_go_home"):
            _log("C", f"quiz {q}: go_home", t0)
            m.tap(id="soul_test_go_home")
            break
        if m.is_visible(id="soul_test_choice_0"):
            m.tap(id="soul_test_choice_0", index="0")
        elif m.is_visible("跳过"):
            m.tap("跳过")
        else:
            break
    m.report_screenshot(label="C_done")

    # ── D: 进首页 ──
    _log("D", "entering home", t0)
    for i in range(10):
        check_timeout(t0, "D:home")
        if m.is_visible(id="home_page"):
            _log("D", f"round {i}: home", t0)
            break
        if m.is_visible(id="h5_popup_close_btn"):
            m.tap(id="h5_popup_close_btn")
            continue
        if m.is_visible(id="register_finish_skip"):
            m.tap(id="register_finish_skip")
            continue
        handle_all_popups(m)
        time.sleep(1)
    m.report_screenshot(label="D_home")

    # ── E: 注销账号 ──
    _log("E", "delete account", t0)
    handle_all_popups(m)
    _log("E", "tap tab_profile", t0)
    _tap_tab_me(m, _log, t0)
    handle_all_popups(m)
    _log("E", "tap settings", t0)
    _tap_settings(m, _log, t0)

    _log("E", "swipe to 注销账号", t0)
    m.swipe(direction="UP")
    m.tap("注销账号")
    m.wait_for("注销账号", timeout=5000)
    _log("E", "waiting 10s countdown", t0)
    time.sleep(10)  # 服务端强制倒计时

    m.tap("立即注销")
    m.wait_for("确认注销", timeout=5000)
    m.tap("确认注销")
    m.wait_for("OK", timeout=10000)
    m.tap("OK")

    # ── 验证 ──
    m.wait_for(id="login_phone_button", timeout=15000)
    m.report_screenshot(label="E_back_to_login")
    m.assert_visible(id="login_phone_button")
    _log("done", f"total: {time.time() - t0:.0f}s", t0)
