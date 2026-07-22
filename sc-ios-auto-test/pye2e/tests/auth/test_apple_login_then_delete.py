"""Apple 登录 + 注销账号（无人值守版）。

流程状态机：
  启动 App → 检测状态 →
    登录页(A)  → B(Apple 登录) → C(soul_test) → D(首页) → E(注销)
    soul_test  → C(做题) → D(首页) → E(注销)
    已登录首页 → D(dismiss) → E(注销)

系统弹窗使用 OCR 驱动。历史成功耗时约 2m30s。
"""

import time

import pytest

from lib.case_helpers import (
    APP_ID,
    CaseLogger,
    check_timeout,
    detect_state,
    phase_delete_account,
    phase_enter_home,
    phase_soul_test,
)

_logger = CaseLogger("test_apple_login.log")
_log = _logger.log

pytestmark = pytest.mark.ios_only


# ── B: Apple 登录 ──────────────────────────────────────────


def _phase_apple_login(m, t0: float):
    """B: 点击 Apple 登录 → OCR 系统弹窗 → Face ID fallback → passcode。"""
    _log("B", "tap login_apple_button", t0)
    m.tap(id="login_apple_button")
    time.sleep(2)

    result = m.ocr_find("登录")
    _log("B", f"OCR '登录' found={result['found']}", t0)
    if result["found"]:
        m.tap(point=result["point"])
    time.sleep(1)
    m.report_screenshot(label="B_faceid_triggered")

    for i in range(8):
        check_timeout(t0, "B:faceid")
        result = m.ocr_find("通过密码登录")
        if result["found"]:
            _log("B", f"OCR '通过密码登录' found at round {i}", t0)
            m.tap(point=result["point"])
            break
        m.tap(point="50%,93%")
        time.sleep(2)
    else:
        result = m.ocr_find("通过密码登录")
        _log("B", f"OCR '通过密码登录' found={result['found']} (final)", t0)
        if result["found"]:
            m.tap(point=result["point"])
    time.sleep(1)

    result = m.ocr_find("0")
    _log("B", f"OCR key-0 found={result['found']}", t0)
    if result["found"]:
        for _ in range(6):
            m.tap(point=result["point"])
    time.sleep(2)
    m.report_screenshot(label="B_after_passcode")

    _log("B", "waiting for Apple auth callback...", t0)
    for i in range(8):
        check_timeout(t0, "B:post_auth")
        # login_apple_button 命中很快 (~0.2s)；不在登录页则说明已成功
        if not m.is_visible(id="login_apple_button"):
            _log("B", f"round {i}: left login page, auth likely succeeded", t0)
            break
        _log("B", f"round {i}: still on login page, waiting...", t0)
        time.sleep(2)


# ── 主测试 ────────────────────────────────────────────────


@pytest.mark.smoke
@pytest.mark.dynamic
@pytest.mark.order(10)
def test_apple_login_then_delete(m):
    """Apple 登录 + 注销账号全流程。"""
    t0 = time.time()
    _logger.init()

    m.stop_app(APP_ID)
    time.sleep(1)
    m.launch_app(APP_ID)
    m.wait_for("SoulChill", timeout=10000)
    m.report_screenshot(label="A_launched")

    state = detect_state(m, "login_apple_button")
    _log("A", f"detected state: {state}", t0)

    if state == "login_page":
        m.report_screenshot(label="A_login_page")
        _phase_apple_login(m, t0)
        phase_soul_test(m, _log, t0)
        phase_enter_home(m, _log, t0)
    elif state == "mid_flow":
        phase_soul_test(m, _log, t0)
        phase_enter_home(m, _log, t0)
    elif state == "home":
        phase_enter_home(m, _log, t0)
    else:
        m.report_screenshot(label="A_unknown_state")
        pytest.fail(f"Unexpected state after launch: {state}")

    m.report_screenshot(label="D_home_success")
    _log("D", "on home page", t0)

    phase_delete_account(m, _log, t0)
    m.report_screenshot(label="E_deleted")

    m.wait_for(id="login_phone_button", timeout=10000)
    m.report_screenshot(label="E_back_to_login")
    m.assert_visible(id="login_apple_button")

    _log("done", f"total: {time.time() - t0:.0f}s", t0)
