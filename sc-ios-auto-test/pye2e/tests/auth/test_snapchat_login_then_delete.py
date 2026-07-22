"""Snapchat 登录 + 注销账号（无人值守版）。

流程状态机：
  启动 App → 检测状态 →
    登录页(A)  → B(Snapchat 登录) → C(soul_test) → D(首页) → E(注销)
    soul_test  → C(做题) → D(首页) → E(注销)
    已登录首页 → D(dismiss) → E(注销)

Snapchat 登录通过 Snap Kit SDK 跳转到 Snapchat App 授权，
需要设备上已安装 Snapchat 且已登录。
授权页通过 OCR 定位"继续"按钮。
历史成功耗时约 2m。

已知不稳定因素：
  Snap Kit SDK 的跨 App URL Scheme 回调有概率丢失，
  导致 SCSDKLoginClient.login 的 completion 不被触发，
  表现为授权后仍停留在登录页。已加入最多 3 次重试。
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
    phase_register_info_skip,
    phase_soul_test,
    timed_check_ui,
    timed_ocr_find,
)

_logger = CaseLogger("test_snapchat_login.log")
_log = _logger.log


# ── B: Snapchat 登录 ──────────────────────────────────────────


def _try_snapchat_auth(m, t0: float) -> bool:
    """单次 Snapchat 授权尝试。返回 True 表示离开了登录页。"""
    _log("B", "tap login_more_button", t0)
    m.tap(id="login_more_button")
    time.sleep(1)

    _log("B", "tap login_snapchat_button", t0)
    m.tap(id="login_snapchat_button")
    time.sleep(5)

    bottom_region = (60, 0, 100, 100)
    auth_tapped = False
    for i in range(8):
        check_timeout(t0, "B:authorize")

        result = timed_ocr_find(m, "继续", _log, t0, region=bottom_region)
        if result["found"]:
            _log("B", f"round {i}: tap '继续' at {result['point']}", t0)
            m.tap(point=result["point"])
            time.sleep(1)
            auth_tapped = True
            break
        _log("B", f"round {i}: waiting for Snapchat auth page", t0)
        time.sleep(1)

    if not auth_tapped:
        _log("B", "auth page not found in this attempt", t0)
        return False

    _log("B", "waiting for app to resume after Snapchat auth", t0)
    time.sleep(3)

    for i in range(6):
        check_timeout(t0, "B:post_auth")

        if m.is_visible(id="login_more_button"):
            if i >= 2:
                _log("B", f"round {i}: still on login_page, giving up this attempt", t0)
                return False
            _log("B", f"post-auth round {i}: still on login_page", t0)
            time.sleep(3)
            continue

        if m.is_visible(id="register_info_page"):
            _log("B", "returned to register_info", t0)
            return True
        if m.is_visible(id="soul_test_page") or m.is_visible(id="soul_test_choice_0"):
            _log("B", "returned to soul_test", t0)
            return True
        if m.is_visible("跳过"):
            _log("B", "returned to skip page", t0)
            return True

        ui = timed_check_ui(m, _log, t0)
        page = ui["page"]["name"]
        if page in ("home", "register_info", "register_finish", "soul_test"):
            _log("B", f"returned to {page}", t0)
            return True

        _log("B", f"post-auth round {i}: page={page}", t0)
        time.sleep(2)

    return False


def _phase_snapchat_login(m, t0: float):
    """B: Snapchat 登录（含重试）。最多重试 3 次。"""
    for attempt in range(3):
        check_timeout(t0, "B:snapchat_login")
        _log("B", f"=== attempt {attempt + 1} ===", t0)

        if _try_snapchat_auth(m, t0):
            return

        _log("B", f"attempt {attempt + 1} failed, still on login page", t0)
        m.report_screenshot(label=f"B_retry_{attempt}")
        time.sleep(1)

    m.report_screenshot(label="B_all_attempts_failed")
    raise TimeoutError("B: Snapchat login failed after 3 attempts")


# ── 主测试 ────────────────────────────────────────────────


@pytest.mark.smoke
@pytest.mark.dynamic
@pytest.mark.order(12)
def test_snapchat_login_then_delete(m):
    """Snapchat 登录 + 注销账号全流程。"""
    t0 = time.time()
    _logger.init()

    m.stop_app(APP_ID)
    m.launch_app(APP_ID)
    time.sleep(2)
    m.report_screenshot(label="A_launched")
    _log("A", "app launched", t0)

    state = detect_state(m, "login_more_button")
    _log("A", f"detected state: {state}", t0)

    if state == "login_page":
        m.report_screenshot(label="A_login_page")
        _phase_snapchat_login(m, t0)
        phase_soul_test(m, _log, t0, register_fn=phase_register_info_skip)
        phase_enter_home(m, _log, t0)
    elif state == "mid_flow":
        phase_soul_test(m, _log, t0, register_fn=phase_register_info_skip)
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
    m.assert_visible(id="login_more_button")

    _log("done", f"total: {time.time() - t0:.0f}s", t0)
