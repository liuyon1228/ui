# 弹窗处理统一重构设计

> 日期: 2026-06-16
> 状态: 待实施

## 1. 问题概述

当前弹窗处理存在 6 个核心问题：

1. **两套 `dismiss_popups` 实现不一致** — `conftest.py` 和 `pye2e/lib/case_helpers.py` 各自维护一套逻辑，规则集不完全一致（conftest 缺 hasAllow/hasDeny/hasSkip/hasH5PopupClose，但有"去完善"/"去兑换"文字兜底）
2. **新增弹窗需多处同步修改** — popup_rules.py + ui_parser.py + conftest.py + case_helpers.py + server/app/pages/ 至少 4-5 处
3. **`dismiss_popups.yaml` 为死代码** — 存在但未被任何 flow 引用
4. **`room_exit_dialog` 检测无动作** — ui_parser 有检测规则但 POPUP_ACTIONS 无对应关闭动作
5. **check_ui 调用成本高** — 每次 ~0.8s，循环中反复调用导致弹窗处理耗时 4s+
6. **无未知弹窗兜底** — 规则表未覆盖的新弹窗导致 case 直接失败

## 2. 目标

- **单一规则源**：新增弹窗类型只改 `popup_rules.py` 一个文件
- **统一执行层**：消灭 conftest / case_helpers 的重复弹窗处理代码
- **性能优化**：check_ui 短时缓存，减少重复 WDA XML 解析
- **提升覆盖率**：无进展检测 + OCR 兜底，处理未知弹窗
- **向后兼容**：不改变 `m.check_ui()` / `m.tap()` 等外部接口

## 3. 设计

### 3.1 统一规则源 — `pye2e/lib/popup_rules.py`

扩展现有文件，成为所有弹窗策略的唯一定义点：

```python
"""弹窗规则定义 — 供 PopupHandler、Maestro SDK、YAML flow 共用。"""

# ── 原生弹窗关闭规则（check_ui popups.has* 驱动） ──

POPUP_ACTIONS: list[tuple[str, dict]] = [
    ("hasH5PopupClose", {"id": "h5_popup_close_btn"}),
    ("hasNoviceTask",   {"id": "planet novice task close icon"}),
    ("hasPopupClose",   {"id": "popup_close_btn"}),
    ("hasGameClose",    {"id": "Planet gameCloseBtn"}),
    ("hasAllow",        {"text": "允许"}),
    ("hasDeny",         {"text": "不允许"}),
    ("hasGotIt",        {"text": "知道了"}),
    ("hasConfirm",      {"text": "确定"}),
    ("hasSkip",         {"text": "跳过"}),
    ("hasClose",        {"text": "关闭"}),
]

# ── 文字兜底规则（check_ui 未命中时，is_visible 匹配） ──
#    从 conftest.py 的硬编码迁移而来

TEXT_FALLBACK_ACTIONS: list[tuple[str, dict]] = [
    ("去完善", {"point": "50%,95%"}),
    ("去兑换", {"text": "取消"}),
    ("×",     {"text": "×"}),
]

# ── H5/WebView 弹窗三级降级关闭链 ──

H5_CLOSE_CHAIN: list[dict] = [
    {"type": "id",    "value": "h5_popup_close_btn"},
    {"type": "ocr",   "value": "×"},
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
```

### 3.2 统一执行层 — `pye2e/lib/popup_handler.py`（新建）

```python
"""统一弹窗处理器 — 所有弹窗处理的唯一执行入口。"""

import logging
import time
from .popup_rules import (
    POPUP_ACTIONS, TEXT_FALLBACK_ACTIONS,
    H5_CLOSE_CHAIN, SYSTEM_POPUP_KEYWORDS,
)

logger = logging.getLogger(__name__)


class PopupHandler:
    def __init__(self, maestro):
        self.m = maestro

    # ── 公开 API ──

    def dismiss_one(self) -> bool:
        """检测并关闭一个弹窗。返回 True=成功关闭。"""
        # 系统弹窗优先
        if self._is_app_obscured():
            return self._dismiss_system_ocr()
        # check_ui 规则
        if self._dismiss_by_rules():
            return True
        # 文字兜底
        return self._dismiss_by_text_fallback()

    def dismiss_all(self, max_rounds: int = 5) -> int:
        """循环处理所有弹窗直到清空。返回关闭的弹窗数量。

        含无进展检测：连续 2 轮弹窗列表不变时，切换到 OCR 兜底。
        """
        closed_count = 0
        prev_popup_list = ""
        stall_count = 0

        for _ in range(max_rounds):
            # 系统弹窗
            if self._is_app_obscured():
                if self._dismiss_system_ocr():
                    closed_count += 1
                    time.sleep(0.5)
                    continue
                break

            # 获取当前弹窗状态
            ui = self.m.check_ui()
            current_list = ui.get("popups", {}).get("list", "")

            # 无进展检测
            if current_list and current_list == prev_popup_list:
                stall_count += 1
                if stall_count >= 2:
                    logger.warning("popup stall: %s (trying OCR fallback)", current_list)
                    if self._dismiss_ocr_fallback():
                        closed_count += 1
                        stall_count = 0
                        time.sleep(0.5)
                        continue
                    break
            else:
                stall_count = 0
            prev_popup_list = current_list

            # 常规处理
            if not self._dismiss_one_from_ui(ui):
                if not self._dismiss_by_text_fallback():
                    break
            closed_count += 1
            time.sleep(0.5)

        return closed_count

    def close_h5(self) -> None:
        """H5/WebView 弹窗三级降级关闭。"""
        for step in H5_CLOSE_CHAIN:
            match step["type"]:
                case "id":
                    if self.m.is_visible(id=step["value"]):
                        self.m.tap(id=step["value"])
                        return
                case "ocr":
                    try:
                        result = self.m.ocr_find(step["value"])
                        if result["found"]:
                            self.m.tap(point=result["point"])
                            return
                    except Exception:
                        pass
                case "point":
                    self.m.tap(point=step["value"])
                    return

    def dismiss_system(self) -> bool:
        """OCR 处理系统弹窗。"""
        return self._dismiss_system_ocr()

    # ── 内部方法 ──

    def _is_app_obscured(self) -> bool:
        """检查 App 是否被系统弹窗遮挡。
        
        当系统弹窗（SpringBoard）覆盖 App 时，
        WDA XML 中 Application 节点的 visible="false"。
        """
        try:
            xml = self.m.source()
            # Application 节点 visible="false" 是系统弹窗的标志
            # 简化检测：XML 中 Application 存在且 visible 为 false
            return 'XCUIElementTypeApplication' in xml and 'visible="false"' in xml.split('XCUIElementTypeApplication')[1][:100]
        except Exception:
            return False

    def _dismiss_by_rules(self) -> bool:
        """用 check_ui + POPUP_ACTIONS 关闭一个弹窗。"""
        ui = self.m.check_ui()
        return self._dismiss_one_from_ui(ui)

    def _dismiss_one_from_ui(self, ui: dict) -> bool:
        """从已有的 check_ui 结果中关闭一个弹窗。"""
        popups = ui.get("popups", {})
        if not popups.get("list"):
            return False
        for key, tap_arg in POPUP_ACTIONS:
            if popups.get(key):
                if "id" in tap_arg:
                    self.m.tap(id=tap_arg["id"])
                else:
                    self.m.tap(tap_arg["text"])
                logger.info("dismissed popup: %s", key)
                return True
        return False

    def _dismiss_by_text_fallback(self) -> bool:
        """文字兜底：is_visible 匹配 + tap。"""
        for text, action in TEXT_FALLBACK_ACTIONS:
            if self.m.is_visible(text):
                if "point" in action:
                    self.m.tap(point=action["point"])
                elif "text" in action:
                    self.m.tap(action["text"])
                elif "id" in action:
                    self.m.tap(id=action["id"])
                logger.info("dismissed popup (text fallback): '%s'", text)
                return True
        return False

    def _dismiss_system_ocr(self) -> bool:
        """OCR 扫描系统弹窗关键词并点击。"""
        for keywords in SYSTEM_POPUP_KEYWORDS:
            for kw in keywords:
                try:
                    result = self.m.ocr_find(kw)
                    if result["found"]:
                        self.m.tap(point=result["point"])
                        logger.info("dismissed system popup (OCR): '%s'", kw)
                        time.sleep(0.5)
                        return True
                except Exception:
                    continue
        logger.warning("system popup detected but no actionable button found via OCR")
        return False

    def _dismiss_ocr_fallback(self) -> bool:
        """无进展时的 OCR 全屏兜底：截图识别常见关闭文字。"""
        fallback_keywords = ["关闭", "×", "取消", "跳过", "知道了", "确定"]
        for kw in fallback_keywords:
            try:
                result = self.m.ocr_find(kw)
                if result["found"]:
                    self.m.tap(point=result["point"])
                    logger.info("dismissed popup (OCR fallback): '%s'", kw)
                    return True
            except Exception:
                continue
        return False
```

### 3.3 check_ui 缓存 — `_SourceCache` 嵌入 Maestro SDK

在 `pye2e/lib/maestro.py` 中增加：

```python
class _SourceCache:
    """缓存 WDA /source XML，短时间内复用避免重复请求。"""
    
    def __init__(self, ttl: float = 1.5):
        self._ttl = ttl
        self._xml: str = ""
        self._ts: float = 0
        self._parsed: dict | None = None

    def get_xml(self, fetcher) -> str:
        now = time.time()
        if now - self._ts < self._ttl and self._xml:
            return self._xml
        self._xml = fetcher()
        self._ts = now
        self._parsed = None
        return self._xml

    def get_parsed(self, fetcher, parser) -> dict:
        xml = self.get_xml(fetcher)
        if self._parsed is None:
            self._parsed = parser(xml)
        return self._parsed

    def invalidate(self):
        self._ts = 0
        self._parsed = None
```

集成到 Maestro 类：

```python
class Maestro:
    def __init__(self, ...):
        self._source_cache = _SourceCache(ttl=1.5)
    
    def source(self) -> str:
        return self._source_cache.get_xml(self._fetch_raw_source)
    
    def check_ui(self) -> dict:
        return self._source_cache.get_parsed(self._fetch_raw_source, _parse)
    
    def tap(self, ...):
        result = self._post("/tap", ...)
        self._source_cache.invalidate()  # 写操作后失效
        return result
    
    # swipe, input, erase 同理
```

关键约束：
- TTL = 1.5s — 弹窗动画完成后足够失效
- 所有写操作（tap/swipe/input/erase）后立即 invalidate
- 不影响 case 直接调用 `m.check_ui()` 的语义

### 3.4 调用方改造

#### conftest.py

```python
# 删除本地 dismiss_popups 函数（~50行）
# 改为：
from pye2e.lib.popup_handler import PopupHandler

@pytest.fixture
def app(m):
    m.stop_app(APP_ID)
    time.sleep(2)
    m.launch_app(APP_ID)
    time.sleep(3)
    m.wait_for("SoulChill", timeout=30000)
    PopupHandler(m).dismiss_all()
    return m
```

#### case_helpers.py

```python
from .popup_handler import PopupHandler

def dismiss_popups(m) -> bool:
    return PopupHandler(m).dismiss_one()

def handle_all_popups(m):
    PopupHandler(m).dismiss_all()

def close_h5_popup(m, log=None, t0: float = 0):
    PopupHandler(m).close_h5()
```

保持函数签名不变，内部委托给 PopupHandler。现有 case 无需修改。

#### maestro.py `_dismiss_one_popup`

```python
def _dismiss_one_popup(self) -> bool:
    from .popup_handler import PopupHandler
    return PopupHandler(self).dismiss_one()
```

### 3.5 死代码清理

- 删除 `conftest.py` 中的 `dismiss_popups` 本地实现
- 标记 `flows/common/dismiss_popups.yaml`（复数）为废弃或删除（未被任何 flow 引用）
- 在 `popup_rules.py` 中为 `room_exit_dialog` 补充关闭动作（或确认其不需要自动关闭）

## 4. 文件变更清单

| 文件 | 操作 | 说明 |
|------|------|------|
| `pye2e/lib/popup_rules.py` | **改** | 扩展：新增 TEXT_FALLBACK_ACTIONS / H5_CLOSE_CHAIN / SYSTEM_POPUP_KEYWORDS |
| `pye2e/lib/popup_handler.py` | **新建** | 统一弹窗处理器 PopupHandler |
| `pye2e/lib/maestro.py` | **改** | 新增 _SourceCache；`_dismiss_one_popup` 委托 PopupHandler；tap/swipe 后 invalidate |
| `conftest.py` | **改** | 删除本地 dismiss_popups；app fixture 调用 PopupHandler |
| `pye2e/lib/case_helpers.py` | **改** | dismiss_popups / handle_all_popups / close_h5_popup 委托 PopupHandler |
| `flows/common/dismiss_popups.yaml` | **删/标记废弃** | 死代码 |

## 5. 不变的部分

- `pye2e/lib/ui_parser.py` — 检测逻辑不变，PopupHandler 通过 `m.check_ui()` 调用
- `server/app/pages/` — 服务端页面规则不变（供 YAML flow 的 check_ui.js 使用）
- `flows/common/dismiss_popup.yaml`（单数）— YAML flow 的弹窗处理不变
- 所有现有 Python case — 函数签名不变，无感切换

## 6. 弹窗处理流程图（最终版）

```
dismiss_all(max_rounds=5):
  ┌───────────────────────────────────┐
  │ 系统弹窗？(_is_app_obscured)      │
  │  └─ 是 → OCR 扫描关键词 → tap    │
  │       (失败 → 截图记录 → 退出)    │
  │  └─ 否 → 继续                     │
  ├───────────────────────────────────┤
  │ check_ui + POPUP_ACTIONS          │
  │  └─ 命中 → tap → continue        │
  │  └─ 未命中 → 继续                 │
  ├───────────────────────────────────┤
  │ TEXT_FALLBACK_ACTIONS (is_visible) │
  │  └─ 命中 → tap → continue        │
  │  └─ 未命中 → break               │
  ├───────────────────────────────────┤
  │ 无进展检测：                       │
  │  连续2轮 popup_list 不变？         │
  │  └─ 是 → OCR 全屏兜底            │
  │       (失败 → break)              │
  └───────────────────────────────────┘
```

## 7. 新增弹窗的维护流程

改造后，运营新增弹窗只需：

1. **已有 accessibility ID** → 在 `ui_parser.py` 对应页面的 `popup_rules` 中加检测规则 + 在 `popup_rules.py` `POPUP_ACTIONS` 中加关闭动作（共 2 处，同一模式）
2. **纯文字弹窗** → 在 `popup_rules.py` `TEXT_FALLBACK_ACTIONS` 加一行
3. **系统弹窗新关键词** → 在 `popup_rules.py` `SYSTEM_POPUP_KEYWORDS` 加一行
4. **完全未知弹窗** → 无进展检测 + OCR 兜底自动处理，后续再补规则

对比改造前需要同步修改 conftest + case_helpers + popup_rules + 可能还有各 case，维护成本大幅降低。

## 8. 风险与缓解

| 风险 | 缓解措施 |
|------|----------|
| _SourceCache 缓存导致读到过期状态 | 所有写操作后 invalidate；TTL 仅 1.5s |
| OCR 兜底误点正常页面元素 | 仅在无进展（弹窗列表不变 2 轮）时才触发 |
| `_is_app_obscured` 误判 | 仅检查 Application visible="false"，该特征对系统弹窗高度可靠 |
| 改造后现有 case 回归 | 函数签名不变；建议跑一轮全量 case 回归 |
