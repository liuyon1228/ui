"""Facebook 登录 + 注销账号（无人值守版）。

流程状态机：
  启动 App → 检测状态 →
    登录页(A)  → B(Facebook 登录) → C(soul_test) → D(首页) → E(注销)
    soul_test  → C(做题) → D(首页) → E(注销)
    已登录首页 → D(dismiss) → E(注销)

Facebook 登录通过 FBSDKLoginKit 弹出 WebView（limited.facebook.com），
设备上需已安装 Facebook 或能通过 WebView 完成授权。
授权页通过 OCR 定位"继续"按钮（底部蓝色按钮文字包含用户名）。
历史成功耗时约 2-3m。

已知不稳定因素：
  1. OCR 搜索"继续"可能误匹配页面正文"要继续吗？"，
     需使用 region 限制扫描区域（底部 30%）以精准定位按钮。
  2. Facebook SDK WebView 回调有概率丢失，已加入最多 3 次重试。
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
    safe_screenshot,
    timed_check_ui,
    timed_ocr_find,
)

_logger = CaseLogger("test_facebook_login.log")
_log = _logger.log


# ── B: Facebook 登录 ──────────────────────────────────────────


def _try_facebook_auth(m, t0: float) -> bool:
    """单次 Facebook 授权尝试。返回 True 表示离开了登录页。"""
    _log("B", "tap login_facebook_button", t0)
    m.tap(id="login_facebook_button")
    time.sleep(3)
    safe_screenshot(m, "B_facebook_triggered")

    bottom_region = (70, 0, 100, 100)
    auth_tapped = False

    for i in range(10):
        check_timeout(t0, "B:authorize")

        result = timed_ocr_find(m, "继续", _log, t0, region=bottom_region)
        if result["found"]:
            _log("B", f"round {i}: tap '继续' at {result['point']}", t0)
            m.tap(point=result["point"])
            time.sleep(2)
            safe_screenshot(m, "B_auth_tapped")
            auth_tapped = True
            break

        # 快判：仍在登录页（WebView 没弹出）
        if m.is_visible(id="login_facebook_button"):
            _log("B", f"round {i}: still on login_page, WebView didn't open", t0)
            return False

        _log("B", f"round {i}: waiting for Facebook auth page", t0)
        time.sleep(2)

    if not auth_tapped:
        _log("B", "auth button not found in this attempt", t0)
        return False

    # 等待返回 App
    _log("B", "waiting for app to resume after Facebook auth", t0)
    time.sleep(3)

    for i in range(8):
        check_timeout(t0, "B:post_auth")

        # 快判：仍在登录页 → 回调丢失
        if m.is_visible(id="login_facebook_button"):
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
        if page in ("home", "register_info", "register_finish"):
            _log("B", f"returned to {page}", t0)
            return True

        _log("B", f"post-auth round {i}: page={page}", t0)
        time.sleep(2)

    safe_screenshot(m, "B_post_auth_timeout")
    return False


def _phase_facebook_login(m, t0: float):
    """B: Facebook 登录（含重试）。最多尝试 3 次。"""
    for attempt in range(3):
        check_timeout(t0, "B:facebook_login")
        _log("B", f"=== attempt {attempt + 1} ===", t0)

        if _try_facebook_auth(m, t0):
            return

        _log("B", f"attempt {attempt + 1} failed, still on login page", t0)
        safe_screenshot(m, f"B_retry_{attempt}")
        time.sleep(2)

    safe_screenshot(m, "B_all_attempts_failed")
    raise TimeoutError("B: Facebook login failed after 3 attempts")


# ── 主测试 ────────────────────────────────────────────────


@pytest.mark.smoke
@pytest.mark.dynamic
@pytest.mark.order(13)
def test_facebook_login_then_delete(m):
    """Facebook 登录 + 注销账号全流程。"""
    t0 = time.time()
    _logger.init()

    m.stop_app(APP_ID)
    m.launch_app(APP_ID)
    time.sleep(2)
    m.report_screenshot(label="A_launched")
    _log("A", "app launched", t0)

    state = detect_state(m, "login_facebook_button")
    _log("A", f"detected state: {state}", t0)

    if state == "login_page":
        m.report_screenshot(label="A_login_page")
        _phase_facebook_login(m, t0)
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
    m.assert_visible(id="login_facebook_button")

    _log("done", f"total: {time.time() - t0:.0f}s", t0)
