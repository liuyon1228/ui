"""弹窗规则定义 — 唯一规则源，供 PopupHandler / Maestro SDK / case_helpers 共用。

POPUP_ACTIONS: check_ui popups.has* 驱动的关闭规则
TEXT_FALLBACK_ACTIONS: check_ui 未命中时的 is_visible 文字兜底
H5_CLOSE_CHAIN: H5/WebView 弹窗三级降级关闭链
SYSTEM_POPUP_KEYWORDS: 系统弹窗 OCR 关键词（多语言）
OCR_FALLBACK_KEYWORDS: 无进展时 OCR 全屏兜底关键词
"""

# ── 原生弹窗关闭规则（check_ui popups.has* 驱动） ──

POPUP_ACTIONS: list[tuple[str, dict]] = [
    ("hasH5PopupClose", {"id": "h5_popup_close_btn"}),
    ("hasNoviceTask", {"id": "planet novice task close icon"}),
    ("hasPopupClose", {"id": "popup_close_btn"}),
    ("hasGameClose", {"id": "Planet gameCloseBtn"}),
    ("hasAllow", {"text": "允许"}),
    ("hasDeny", {"text": "不允许"}),
    ("hasGotIt", {"text": "知道了"}),
    ("hasConfirm", {"text": "确定"}),
    ("hasSkip", {"text": "跳过"}),
    ("hasClose", {"text": "关闭"}),
]

# ── 文字兜底规则（check_ui 未命中时 is_visible 匹配） ──

TEXT_FALLBACK_ACTIONS: list[tuple[str, dict]] = [
    ("仍然退出", {"text": "仍然退出"}),
    ("去兑换", {"text": "取消"}),
    ("×", {"text": "×"}),
]

# ── ID 兜底规则（直接 is_visible(id=) 检测并点击） ──

ID_FALLBACK_ACTIONS: list[str] = []

# ── 模板匹配关闭按钮（OpenCV 图形匹配，用于 OCR 无法识别的纯图形按钮） ──
# 格式: (模板文件名, ROI区域或None) — ROI=(x%, y%, w%, h%) 可选，None=全图搜索
# 策略: 截图和模板都归一化到 1x 后灰度匹配，自动适配 @2x/@3x 资源

TEMPLATE_CLOSE_BUTTONS: list[tuple[str, tuple[float, float, float, float] | None]] = [
    ("close_discount_gift_pop@2x.png", None),
    ("planet_novice_task_close_icon@2x.png", None),
    ("profile_modify_avatar_close@2x.png", None),
    ("room_setting_close@2x.png", None),
]

# ── H5/WebView 弹窗三级降级关闭链 ──

H5_CLOSE_CHAIN: list[dict] = [
    {"type": "id", "value": "h5_popup_close_btn"},
    {"type": "ocr", "value": "×"},
    {"type": "point", "value": "92%,19%"},
]

# ── 系统弹窗 OCR 关键词（多语言） ──

SYSTEM_POPUP_KEYWORDS: list[list[str]] = [
    ["允许", "Allow"],
    ["不允许", "Don't Allow"],
    ["继续", "Continue"],
    ["取消", "Cancel"],
    ["知道了", "OK"],
]

# ── OCR 兜底关键词（无进展时使用） ──

OCR_FALLBACK_KEYWORDS: list[str] = ["关闭", "×", "取消", "跳过", "知道了", "确定"]
