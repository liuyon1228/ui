"""登录+注销类 E2E 测试的公共阶段函数。

各 case（Apple/Google/Facebook/Snapchat）的登录阶段各不相同，
但后续的 soul_test、register_info、enter_home、delete_account 阶段高度复用。
本模块提取这些公共逻辑，减少 ~400 行重复代码。
"""

import os
import random
import time

from .platform_config import get_app_id

APP_ID = get_app_id()
TOTAL_TIMEOUT = 300
PHASE_TIMEOUT = 60

# go_home 后可能落在这些已登录 tab 页面中的任何一个
_LOGGED_IN_PAGES = frozenset({"home", "live_list", "feed", "message"})


# ── 日志与超时 ────────────────────────────────────────────────


class CaseLogger:
    """每个 case 的日志实例，避免全局变量。"""

    def __init__(self, log_name: str):
        self._log_name = log_name
        self._file = None

    def init(self):
        report_dir = os.environ.get("MAESTRO_REPORT_DIR", "")
        if report_dir and os.path.isdir(report_dir):
            path = os.path.join(report_dir, self._log_name)
            self._file = open(path, "a", encoding="utf-8")

    def log(self, tag: str, msg: str, t0: float):
        line = f"[{tag}] {msg} ({time.time() - t0:.0f}s)"
        print(line)
        if self._file:
            self._file.write(line + "\n")
            self._file.flush()


def check_timeout(t0: float, label: str = "total"):
    if time.time() - t0 > TOTAL_TIMEOUT:
        raise TimeoutError(f"{label}: exceeded {TOTAL_TIMEOUT}s")


def timed_check_ui(m, log, t0: float) -> dict:
    start = time.time()
    result = m.check_ui()
    elapsed = time.time() - start
    log("perf", f"check_ui={elapsed:.1f}s page={result['page']['name']}", t0)
    return result


def timed_ocr_find(m, text: str, log, t0: float, region=None) -> dict:
    start = time.time()
    try:
        result = m.ocr_find(text, region=region)
    except Exception as e:
        elapsed = time.time() - start
        log("perf", f"ocr_find('{text}') FAILED in {elapsed:.1f}s: {e}", t0)
        return {"found": False, "text": text, "point": ""}
    elapsed = time.time() - start
    log("perf", f"ocr_find('{text}', region={region})={elapsed:.1f}s found={result['found']}", t0)
    return result


def safe_screenshot(m, label: str):
    from .case_capture import capture_case_screenshot

    capture_case_screenshot(m, label)


# ── 状态检测 ────────────────────────────────────────────────


def detect_state(m, login_button_id: str) -> str:
    """检测 App 当前状态。login_button_id 是各登录方式的按钮 ID。"""
    if m.is_visible(id=login_button_id):
        return "login_page"
    if m.is_visible(id="soul_test_page"):
        return "mid_flow"
    if m.is_visible("跳过"):
        return "mid_flow"

    ui = m.check_ui()
    page = ui["page"]["name"]
    if page in _LOGGED_IN_PAGES:
        return "home"
    if page in ("register_info", "register_finish", "webview_overlay"):
        return "mid_flow"
    return "unknown"


# ── 弹窗处理 ────────────────────────────────────────────────

from .popup_handler import PopupHandler


def dismiss_popups(m) -> bool:
    """用 check_ui 检测弹窗并关闭一个。返回 True 表示处理了一个弹窗。"""
    return PopupHandler(m).dismiss_one()


def handle_all_popups(m):
    """循环处理所有弹窗直到清空。"""
    PopupHandler(m).dismiss_all()


def close_h5_popup(m, log=None, t0: float = 0):
    """关闭 H5 WebView 弹窗，三级降级：原生 ID → OCR × → 坐标兜底。"""
    PopupHandler(m).close_h5()


# ── C: Soul Test 做题 ─────────────────────────────────────


def do_quiz(m, log, t0: float):
    """连续做题，紧凑循环。"""
    for q in range(8):
        check_timeout(t0, "C:quiz")
        if not m.is_visible(id="soul_test_choice_0"):
            log("C", f"quiz {q}: no choice visible, break", t0)
            break
        log("C", f"quiz {q}: choice_0", t0)
        m.tap(id="soul_test_choice_0", index="0")
        time.sleep(1)


def phase_soul_test(m, log, t0: float, register_fn=None):
    """C: 跳过介绍 → 做题 → go_home → register → 到首页。

    register_fn: 可选的注册信息填写函数，默认使用 phase_register_info。

    优化策略：go_home / close_h5_popup 之后直接用 check_ui 导航到
    下一步，避免循环顶部 4 个 is_visible 的无效重试（每个未命中 ~3.5s）。
    """
    if register_fn is None:
        register_fn = phase_register_info
    phase_start = time.time()

    skip_is_visible = False

    for i in range(15):
        check_timeout(t0, "C:soul_test")
        if time.time() - phase_start > PHASE_TIMEOUT:
            m.report_screenshot(label="C_stuck")
            raise TimeoutError(f"C: stuck in soul_test for {PHASE_TIMEOUT}s")

        if not skip_is_visible:
            if m.is_visible(id="soul_test_go_home"):
                log("C", f"step {i}: go_home", t0)
                m.tap(id="soul_test_go_home", index="0")
                time.sleep(1)
                skip_is_visible = True
                continue

            if m.is_visible(id="soul_test_choice_0"):
                log("C", f"step {i}: enter quiz loop", t0)
                do_quiz(m, log, t0)
                continue

            if m.is_visible(id="register_info_page"):
                log("C", f"step {i}: fill register_info", t0)
                register_fn(m, log, t0)
                phase_start = time.time()
                continue

            if m.is_visible("跳过"):
                log("C", f"step {i}: skip intro", t0)
                m.tap("跳过")
                time.sleep(1)
                continue

        expect_webview = skip_is_visible
        skip_is_visible = False

        if expect_webview:
            if m.is_visible(id="h5_popup_close_btn"):
                log("C", f"step {i}: close webview (fast id)", t0)
                m.tap(id="h5_popup_close_btn")
                time.sleep(0.5)
                skip_is_visible = True
                continue
            if m.is_visible(id="home_page"):
                log("C", f"step {i}: on home (fast id), done", t0)
                return

        ui = timed_check_ui(m, log, t0)
        page = ui["page"]["name"]

        if page in _LOGGED_IN_PAGES:
            log("C", f"step {i}: on {page}, done", t0)
            return
        if page == "webview_overlay":
            log("C", f"step {i}: close webview", t0)
            close_h5_popup(m, log, t0)
            time.sleep(0.5)
            skip_is_visible = True
            continue
        if page == "register_finish":
            log("C", f"step {i}: skip register_finish", t0)
            m.tap(id="register_finish_skip")
            time.sleep(0.5)
            continue
        if page == "soul_test":
            log("C", f"step {i}: back to soul_test elements", t0)
            continue

        if page == "login_page":
            log("C", f"step {i}: still on login_page, auth may have failed", t0)
            m.report_screenshot(label=f"C_login_page_{i}")

        dismiss_popups(m)
        log("C", f"step {i}: page={page}, waiting", t0)
        time.sleep(1)


# ── C2: 注册信息填写 ─────────────────────────────────────


def phase_register_info(m, log, t0: float):
    """C2: 在 register_info 页面选性别 + 拨动生日 picker。防御式实现。"""
    log("C2", "start register_info", t0)
    m.report_screenshot(label="C2_register_info")

    gender_id = random.choice(["register_gender_male", "register_gender_female"])
    if m.is_visible(id=gender_id):
        log("C2", f"select {gender_id}", t0)
        m.tap(id=gender_id)
        time.sleep(0.5)

    if m.is_visible(id="register_birthday"):
        log("C2", "open birthday picker", t0)
        m.tap(id="register_birthday")
        time.sleep(1)

        for start, end in [("80%,55%", "80%,62%"), ("20%,55%", "20%,48%"), ("50%,55%", "50%,62%")]:
            m.swipe(start=start, end=end, duration=300)
            time.sleep(0.3)

        if m.is_visible(id="birthday_picker_save"):
            m.tap(id="birthday_picker_save")
        time.sleep(0.5)

    m.report_screenshot(label="C2_register_filled")

    for btn_id in ("register_info_continue", "register_info_skip"):
        if m.is_visible(id=btn_id):
            log("C2", f"tap {btn_id}", t0)
            m.tap(id=btn_id)
            break
    else:
        if m.is_visible("跳过"):
            log("C2", "fallback: tap text skip", t0)
            m.tap("跳过")
    time.sleep(1)


def phase_register_info_skip(m, log, t0: float):
    """C2: 在 register_info 页面直接跳过（Snapchat 等不需填写信息）。"""
    log("C2", "skip register_info", t0)
    m.tap("跳过")
    time.sleep(1)


# ── D: 进入首页 ───────────────────────────────────────────


def phase_enter_home(m, log, t0: float):
    """D: 处理弹窗/webview 直到已登录页面。先用 is_visible 快判，未命中再降级 check_ui。"""
    for i in range(10):
        check_timeout(t0, "D:enter_home")

        if m.is_visible(id="home_page"):
            log("D", f"round {i}: on home (fast id)", t0)
            return

        ui = timed_check_ui(m, log, t0)
        page = ui["page"]["name"]
        if page in _LOGGED_IN_PAGES:
            log("D", f"round {i}: on {page}", t0)
            return
        log("D", f"round {i}: page={page}", t0)

        if page == "webview_overlay":
            close_h5_popup(m, log, t0)
            time.sleep(0.5)
            continue

        handle_all_popups(m)
        time.sleep(0.5)

    ui = timed_check_ui(m, log, t0)
    if ui["page"]["name"] not in _LOGGED_IN_PAGES:
        m.report_screenshot(label="D_not_home")
        raise AssertionError("D: failed to reach home page")


# ── 导航辅助 ────────────────────────────────────────────────


def _tap_tab_me(m, log=None, t0: float = 0):
    """点击"我" tab，优先 ID → 文本兜底。"""
    _lg = log if log else lambda *a: None
    if m.is_visible(id="tab_profile"):
        _lg("nav", "tap tab_profile (ID)", t0)
        m.tap(id="tab_profile")
    else:
        _lg("nav", "tap '我' (text fallback)", t0)
        m.tap("我")


def _tap_settings(m, log=None, t0: float = 0):
    """点击设置按钮并等待设置页，ID → 坐标兜底。"""
    _lg = log if log else lambda *a: None
    if m.is_visible(id="settings_button"):
        _lg("nav", "tap settings_button (ID)", t0)
        m.tap(id="settings_button")
    else:
        _lg("nav", "tap settings (fallback 95%,10%)", t0)
        m.tap(point="95%,10%")

    if m.is_visible(id="settings_page"):
        return
    m.wait_for("设置", timeout=5000)


def logout_from_home(m, log=None, t0: float = 0):
    """从首页登出：我 → 设置 → 登出 → 确认。"""
    _lg = log if log else lambda *a: None
    _tap_tab_me(m, log, t0)
    time.sleep(1)
    handle_all_popups(m)
    _tap_settings(m, log, t0)
    m.tap("登出")
    time.sleep(1)
    m.tap(point="73%,57%")
    _lg("nav", "logged out", t0)


# ── E: 注销账号 ───────────────────────────────────────────


def phase_delete_account(m, log, t0: float):
    """E: 我 → 设置 → 注销账号 → 倒计时 → 确认。"""
    log("E", "start delete", t0)
    handle_all_popups(m)

    _tap_tab_me(m, log, t0)
    time.sleep(2)
    handle_all_popups(m)
    _tap_settings(m, log, t0)

    m.swipe(direction="UP")
    time.sleep(0.5)
    m.tap("注销账号")

    m.assert_visible("注销账号")
    log("E", "waiting 10s countdown", t0)
    time.sleep(10)

    m.tap("立即注销")
    m.wait_for("确认注销", timeout=5000)
    m.tap("确认注销")
    m.wait_for("OK", timeout=10000)
    m.tap("OK")
    log("E", "account deleted", t0)
