"""Google 登录 + 注销账号（无人值守版）。

流程状态机：
  启动 App → 检测状态 →
    登录页(A)  → B(Google 登录) → C(soul_test) → D(首页) → E(注销)
    soul_test  → C(做题) → D(首页) → E(注销)
    已登录首页 → D(dismiss) → E(注销)

Google 登录会弹出 GIDSignIn WebView（accounts.google.com），
需要通过 OCR 定位邮箱和确认按钮。

WebView 期间 WDA 容易出现 error code:3 断连，
因此 report_screenshot 等非关键调用都用 safe_screenshot 保护。

已知不稳定因素：
  1. WebView 弹出/关闭时 WDA 短暂断连（error code:3）
  2. OCR "继续" 可能误匹配标题 "继续前往SoulChill"，需用 region 限制
  3. 账号选择页和确认页的 WebView 加载可能较慢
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

_logger = CaseLogger("test_google_login.log")
_log = _logger.log


# ── B: Google 登录 ──────────────────────────────────────────


def _try_google_auth(m, t0: float) -> bool:
    """单次 Google 授权尝试。返回 True 表示离开了登录页。

    WebView 流程（accounts.google.com）：
      1. 点击 login_google_button → WebView 弹出
      2. "请选择账号" 页面 → OCR 找 gmail.com 点击
         可能先出现 "知道了"(Developer Info) 弹窗，需先关闭
      3. "您正在重新登录SoulChill" 确认页 → OCR 找底部"继续"按钮
         必须用 region=(60,0,80,100) 避免误匹配标题 "继续前往SoulChill"
      4. 返回 App → register_info / soul_test / home
    """
    _log("B", "tap login_google_button", t0)
    m.tap(id="login_google_button")

    _log("B", "waiting 5s for WebView to load and WDA to stabilize", t0)
    time.sleep(5)
    safe_screenshot(m, "B_google_triggered")

    # B-1: 在账号选择页选择 Google 账号
    account_selected = False
    for i in range(12):
        check_timeout(t0, "B:select_account")

        result = timed_ocr_find(m, "知道了", _log, t0)
        if result["found"]:
            _log("B", f"round {i}: dismiss Developer Info popup", t0)
            m.tap(point=result["point"])
            time.sleep(1)
            continue

        result = timed_ocr_find(m, "gmail.com", _log, t0)
        if result["found"]:
            _log("B", f"round {i}: selecting gmail account at {result['point']}", t0)
            m.tap(point=result["point"])
            time.sleep(2)
            safe_screenshot(m, "B_account_selected")
            account_selected = True
            break

        if m.is_visible(id="login_google_button"):
            _log("B", f"round {i}: still on login_page, WebView didn't open", t0)
            return False

        _log("B", f"round {i}: waiting for account picker", t0)
        time.sleep(3)

    if not account_selected:
        safe_screenshot(m, "B_no_account")
        _log("B", "account picker did not appear", t0)
        return False

    # B-2: 确认授权页 → 点击底部"继续"按钮
    confirm_region = (60, 0, 80, 100)
    confirmed = False
    for i in range(10):
        check_timeout(t0, "B:confirm")

        if m.is_visible(id="register_info_page"):
            _log("B", "skipped confirm page, already on register_info", t0)
            return True
        if m.is_visible(id="soul_test_page") or m.is_visible(id="soul_test_choice_0"):
            _log("B", "skipped confirm page, already on soul_test", t0)
            return True

        for text in ("继续", "Continue"):
            result = timed_ocr_find(m, text, _log, t0, region=confirm_region)
            if result["found"]:
                _log("B", f"round {i}: tap '{text}' at {result['point']}", t0)
                m.tap(point=result["point"])
                time.sleep(3)
                safe_screenshot(m, "B_confirmed")
                confirmed = True
                break
        if confirmed:
            break

        _log("B", f"round {i}: waiting for confirm page", t0)
        time.sleep(2)

    if not confirmed:
        _log("B", "no confirm button found, may have auto-continued", t0)

    # B-3: 等待返回 App
    _log("B", "waiting for app to resume after Google auth", t0)
    time.sleep(3)

    for i in range(8):
        check_timeout(t0, "B:post_auth")

        if m.is_visible(id="login_google_button"):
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


def _phase_google_login(m, t0: float):
    """B: Google 登录（含重试）。最多尝试 3 次。"""
    for attempt in range(3):
        check_timeout(t0, "B:google_login")
        _log("B", f"=== attempt {attempt + 1} ===", t0)

        if _try_google_auth(m, t0):
            return

        _log("B", f"attempt {attempt + 1} failed, still on login page", t0)
        safe_screenshot(m, f"B_retry_{attempt}")
        time.sleep(2)

    safe_screenshot(m, "B_all_attempts_failed")
    raise TimeoutError("B: Google login failed after 3 attempts")


# ── 主测试 ────────────────────────────────────────────────


@pytest.mark.smoke
@pytest.mark.dynamic
@pytest.mark.order(11)
def test_google_login_then_delete(m):
    """Google 登录 + 注销账号全流程。"""
    t0 = time.time()
    _logger.init()

    m.stop_app(APP_ID)
    m.launch_app(APP_ID)
    time.sleep(2)
    m.report_screenshot(label="A_launched")
    _log("A", "app launched", t0)

    state = detect_state(m, "login_google_button")
    _log("A", f"detected state: {state}", t0)

    if state == "login_page":
        m.report_screenshot(label="A_login_page")
        _phase_google_login(m, t0)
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
    m.assert_visible(id="login_google_button")

    _log("done", f"total: {time.time() - t0:.0f}s", t0)
