# Popup Handler 统一重构 — 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将分散在 conftest / case_helpers / maestro SDK 三处的弹窗处理逻辑统一到 PopupHandler，并增加 check_ui 缓存和未知弹窗兜底。

**Architecture:** 新建 `popup_handler.py` 作为统一执行层，扩展 `popup_rules.py` 为唯一规则源；在 Maestro SDK 中嵌入 `_SourceCache` 减少重复 WDA XML 请求；调用方（conftest / case_helpers / maestro._dismiss_one_popup）全部委托给 PopupHandler。

**Tech Stack:** Python 3.12, pytest, maestro-runner serve (HTTP API), WDA, PaddleOCR

**Spec:** `docs/superpowers/specs/2026-06-16-popup-handler-redesign.md`

---

## 文件结构

| 文件 | 操作 | 职责 |
|------|------|------|
| `pye2e/lib/popup_rules.py` | 修改 | 唯一规则源：POPUP_ACTIONS + TEXT_FALLBACK_ACTIONS + H5_CLOSE_CHAIN + SYSTEM_POPUP_KEYWORDS |
| `pye2e/lib/popup_handler.py` | 新建 | 统一弹窗处理器 PopupHandler 类 |
| `pye2e/lib/maestro.py` | 修改 | 嵌入 _SourceCache；source()/check_ui() 走缓存；写操作后 invalidate；_dismiss_one_popup 委托 PopupHandler |
| `conftest.py` | 修改 | 删除本地 dismiss_popups 函数；app fixture 调用 PopupHandler |
| `pye2e/lib/case_helpers.py` | 修改 | dismiss_popups/handle_all_popups/close_h5_popup 委托 PopupHandler |
| `flows/common/dismiss_popups.yaml` | 删除 | 死代码（未被引用） |
| `pye2e/tests/test_popup_handler.py` | 新建 | PopupHandler 单元测试 |

---

## Task 1: 扩展 popup_rules.py

**Files:**
- Modify: `pye2e/lib/popup_rules.py`

- [ ] **Step 1: 在现有 POPUP_ACTIONS 之后添加新规则集**

在 `pye2e/lib/popup_rules.py` 文件末尾追加以下内容：

```python
# ── 文字兜底规则（check_ui 未命中时 is_visible 匹配） ──
# 从 conftest.py dismiss_popups 硬编码迁移

TEXT_FALLBACK_ACTIONS: list[tuple[str, dict]] = [
    ("去完善", {"point": "50%,95%"}),
    ("去兑换", {"text": "取消"}),
    ("×",     {"text": "×"}),
]

# ── H5/WebView 弹窗三级降级关闭链 ──
# 从 case_helpers.py close_h5_popup 提取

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

# ── OCR 兜底关键词（无进展时使用） ──

OCR_FALLBACK_KEYWORDS: list[str] = ["关闭", "×", "取消", "跳过", "知道了", "确定"]
```

- [ ] **Step 2: 验证 import 正常**

Run: `cd /Users/user/Documents/Cursor/auto-test && python -c "from pye2e.lib.popup_rules import POPUP_ACTIONS, TEXT_FALLBACK_ACTIONS, H5_CLOSE_CHAIN, SYSTEM_POPUP_KEYWORDS, OCR_FALLBACK_KEYWORDS; print('OK', len(POPUP_ACTIONS), len(TEXT_FALLBACK_ACTIONS))"`
Expected: `OK 10 3`

- [ ] **Step 3: Commit**

```bash
git add pye2e/lib/popup_rules.py
git commit -m "feat(popup): extend popup_rules with fallback/h5/system/ocr rules"
```

---

## Task 2: 新建 PopupHandler

**Files:**
- Create: `pye2e/lib/popup_handler.py`

- [ ] **Step 1: 创建 popup_handler.py**

```python
"""统一弹窗处理器 — 所有弹窗处理的唯一执行入口。

用法:
    from lib.popup_handler import PopupHandler

    handler = PopupHandler(m)
    handler.dismiss_all()       # 循环清除所有弹窗
    handler.dismiss_one()       # 关闭一个弹窗
    handler.close_h5()          # H5 弹窗三级降级
    handler.dismiss_system()    # OCR 处理系统弹窗
"""

import logging
import time

from .popup_rules import (
    POPUP_ACTIONS,
    TEXT_FALLBACK_ACTIONS,
    H5_CLOSE_CHAIN,
    SYSTEM_POPUP_KEYWORDS,
    OCR_FALLBACK_KEYWORDS,
)

logger = logging.getLogger(__name__)


class PopupHandler:
    """统一弹窗处理器。所有弹窗处理逻辑的单一入口。"""

    def __init__(self, maestro):
        self.m = maestro

    # ── 公开 API ──────────────────────────────────────────────

    def dismiss_one(self) -> bool:
        """检测并关闭一个弹窗。返回 True=成功关闭了弹窗。

        优先级: 系统弹窗(OCR) → check_ui 规则 → 文字兜底
        """
        if self._is_app_obscured():
            return self._dismiss_system_ocr()
        if self._dismiss_by_rules():
            return True
        return self._dismiss_by_text_fallback()

    def dismiss_all(self, max_rounds: int = 5) -> int:
        """循环处理所有弹窗直到清空。返回关闭的弹窗数量。

        含无进展检测: 连续 2 轮弹窗列表不变时，切换到 OCR 兜底。
        """
        closed = 0
        prev_popup_list = ""
        stall_count = 0

        for _ in range(max_rounds):
            if self._is_app_obscured():
                if self._dismiss_system_ocr():
                    closed += 1
                    time.sleep(0.5)
                    continue
                break

            ui = self.m.check_ui()
            current_list = ui.get("popups", {}).get("list", "")

            if current_list and current_list == prev_popup_list:
                stall_count += 1
                if stall_count >= 2:
                    logger.warning("popup stall detected: %s", current_list)
                    if self._dismiss_ocr_fallback():
                        closed += 1
                        stall_count = 0
                        time.sleep(0.5)
                        continue
                    break
            else:
                stall_count = 0
            prev_popup_list = current_list

            if self._dismiss_one_from_ui(ui):
                closed += 1
                time.sleep(0.5)
                continue

            if self._dismiss_by_text_fallback():
                closed += 1
                time.sleep(0.5)
                continue

            break

        return closed

    def close_h5(self) -> None:
        """H5/WebView 弹窗三级降级关闭: ID → OCR "×" → 坐标兜底。"""
        for step in H5_CLOSE_CHAIN:
            if step["type"] == "id":
                if self.m.is_visible(id=step["value"]):
                    self.m.tap(id=step["value"])
                    return
            elif step["type"] == "ocr":
                try:
                    result = self.m.ocr_find(step["value"])
                    if result["found"]:
                        self.m.tap(point=result["point"])
                        return
                except Exception:
                    pass
            elif step["type"] == "point":
                self.m.tap(point=step["value"])
                return

    def dismiss_system(self) -> bool:
        """OCR 处理系统弹窗。"""
        return self._dismiss_system_ocr()

    # ── 内部方法 ──────────────────────────────────────────────

    def _is_app_obscured(self) -> bool:
        """检查 App 是否被系统弹窗遮挡。

        系统弹窗(SpringBoard)覆盖 App 时，WDA XML 中
        Application 节点的 visible="false"。
        """
        try:
            xml = self.m.source()
            marker = "XCUIElementTypeApplication"
            idx = xml.find(marker)
            if idx == -1:
                return False
            snippet = xml[idx:idx + len(marker) + 100]
            return 'visible="false"' in snippet
        except Exception:
            return False

    def _dismiss_by_rules(self) -> bool:
        """check_ui + POPUP_ACTIONS 关闭一个弹窗。"""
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
        """文字兜底: is_visible 匹配 + tap。"""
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
        logger.warning("system popup detected but no actionable OCR match")
        return False

    def _dismiss_ocr_fallback(self) -> bool:
        """无进展时 OCR 全屏兜底: 截图识别常见关闭文字。"""
        for kw in OCR_FALLBACK_KEYWORDS:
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

- [ ] **Step 2: 验证 import 正常**

Run: `cd /Users/user/Documents/Cursor/auto-test && python -c "from pye2e.lib.popup_handler import PopupHandler; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add pye2e/lib/popup_handler.py
git commit -m "feat(popup): add unified PopupHandler class"
```

---

## Task 3: Maestro SDK 嵌入 SourceCache

**Files:**
- Modify: `pye2e/lib/maestro.py:36-46` (类属性和 __init__)
- Modify: `pye2e/lib/maestro.py:150-187` (source 和 check_ui)
- Modify: `pye2e/lib/maestro.py:245-274` (_dismiss_one_popup)
- Modify: `pye2e/lib/maestro.py:58-63` (tap 等写操作)

- [ ] **Step 1: 在 Maestro 类之前添加 _SourceCache**

在 `pye2e/lib/maestro.py` 中，`class Maestro:` 之前插入 _SourceCache 类：

```python
class _SourceCache:
    """缓存 WDA /source XML，短时间内复用避免重复请求。"""

    def __init__(self, ttl: float = 1.5):
        self._ttl = ttl
        self._xml: str = ""
        self._ts: float = 0.0
        self._parsed: dict | None = None

    def get_xml(self, fetcher) -> str:
        import time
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
        self._ts = 0.0
        self._parsed = None
```

- [ ] **Step 2: 修改 Maestro.__init__ 添加缓存实例**

在 `__init__` 中 `self._dismissing = False` 之后添加：

```python
        self._source_cache = _SourceCache(ttl=1.5)
```

- [ ] **Step 3: 添加 _fetch_raw_source 内部方法**

在 `source()` 方法之前添加：

```python
    def _fetch_raw_source(self) -> str:
        """直接从 maestro-runner 获取 WDA XML（不走缓存）。"""
        import time as _time
        for attempt in range(3):
            try:
                resp = self._session.get(f"{self.url}/source", timeout=self.timeout)
                resp.raise_for_status()
                return resp.text
            except Exception:
                if attempt == 2:
                    raise
                logger.warning("_fetch_raw_source attempt %d failed, retrying...", attempt + 1)
                _time.sleep(2)
```

- [ ] **Step 4: 修改 source() 使用缓存**

将现有 `source()` 方法替换为：

```python
    def source(self, retries: int = 3) -> str:
        """获取 UI 层级原始 XML（有短时缓存）。

        maestro-runner /source 直接返回 WDA XML 字符串（非 JSON）。
        """
        return self._source_cache.get_xml(self._fetch_raw_source)
```

- [ ] **Step 5: 修改 check_ui() 使用缓存**

将现有 `check_ui()` 方法替换为：

```python
    def check_ui(self) -> dict:
        """获取 WDA UI 层级并解析为结构化页面/弹窗信息（有短时缓存）。

        Returns:
            {"page": {"name": "home", ...}, "popups": {"list": ..., ...}, ...}
        """
        from .ui_parser import check_ui as _parse
        try:
            return self._source_cache.get_parsed(self._fetch_raw_source, _parse)
        except Exception:
            logger.warning("check_ui: source() failed, returning unknown")
            return {"page": {"name": "unknown"}, "popups": {"list": ""}, "srcLen": 0, "elements": []}
```

- [ ] **Step 6: 在写操作后添加 invalidate**

在 `tap()` 方法中，改为：

```python
    def tap(self, text: str = None, *, id: str = None, point: str = None,
            index: str = None, long_press: bool = False, optional: bool = False) -> dict:
        result = self._post("/tap", {
            "text": text, "id": id, "point": point,
            "index": index, "longPress": long_press, "optional": optional,
        })
        self._source_cache.invalidate()
        return result
```

同理为 `input_text`、`erase_text`、`swipe`、`scroll`、`back` 添加 `self._source_cache.invalidate()`。

- [ ] **Step 7: 修改 _dismiss_one_popup 委托 PopupHandler**

将现有 `_dismiss_one_popup` 方法替换为：

```python
    def _dismiss_one_popup(self) -> bool:
        """检测并关闭一个弹窗（委托给 PopupHandler）。"""
        from .popup_handler import PopupHandler
        self._dismissing = True
        try:
            return PopupHandler(self).dismiss_one()
        finally:
            self._dismissing = False
```

- [ ] **Step 8: 验证 Maestro 可正常实例化**

Run: `cd /Users/user/Documents/Cursor/auto-test && python -c "from pye2e.lib.maestro import Maestro; m = Maestro(); print('OK', hasattr(m, '_source_cache'))"`
Expected: `OK True`

- [ ] **Step 9: Commit**

```bash
git add pye2e/lib/maestro.py
git commit -m "feat(popup): add SourceCache to Maestro + delegate _dismiss_one_popup to PopupHandler"
```

---

## Task 4: 改造 conftest.py

**Files:**
- Modify: `conftest.py:257-317`

- [ ] **Step 1: 在文件顶部添加 import**

在 `conftest.py` 的 `from lib.maestro import Maestro, MaestroError` 行之后添加：

```python
from lib.popup_handler import PopupHandler
```

- [ ] **Step 2: 替换 app fixture 中的 dismiss_popups 调用**

将 `app` fixture 中的 `dismiss_popups(m)` 改为 `PopupHandler(m).dismiss_all()`：

```python
@pytest.fixture
def app(m):
    """每个 case 前重启 App 并等待加载完成。"""
    m.stop_app(APP_ID)
    time.sleep(2)
    m.launch_app(APP_ID)
    time.sleep(3)
    m.wait_for("SoulChill", timeout=30000)
    PopupHandler(m).dismiss_all()
    return m
```

- [ ] **Step 3: 删除本地 dismiss_popups 函数**

删除 `conftest.py` 中从 `def dismiss_popups(m):` 到最后一行 `break` 的整个函数（约行 269-316）。

- [ ] **Step 4: 验证 conftest 导入正常**

Run: `cd /Users/user/Documents/Cursor/auto-test && python -c "import conftest; print('OK')"`
Expected: `OK`

- [ ] **Step 5: Commit**

```bash
git add conftest.py
git commit -m "refactor(popup): conftest delegates popup handling to PopupHandler"
```

---

## Task 5: 改造 case_helpers.py

**Files:**
- Modify: `pye2e/lib/case_helpers.py:97-139`

- [ ] **Step 1: 替换 import 和三个函数**

在 `case_helpers.py` 中，将现有的弹窗处理部分（约行 97-139）替换为委托实现：

```python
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
```

注意：`close_h5_popup` 的 `log` 和 `t0` 参数保留在签名中以保持向后兼容，但内部不再使用（现有调用方传入这些参数不会报错）。

- [ ] **Step 2: 同时删除旧的 popup_rules import**

删除行 `from .popup_rules import POPUP_ACTIONS as _POPUP_ACTIONS`（约行 97）。

- [ ] **Step 3: 验证 case_helpers 导入正常**

Run: `cd /Users/user/Documents/Cursor/auto-test && python -c "from pye2e.lib.case_helpers import dismiss_popups, handle_all_popups, close_h5_popup; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add pye2e/lib/case_helpers.py
git commit -m "refactor(popup): case_helpers delegates to PopupHandler"
```

---

## Task 6: 清理死代码

**Files:**
- Delete: `flows/common/dismiss_popups.yaml`

- [ ] **Step 1: 确认 dismiss_popups.yaml 无引用**

Run: `cd /Users/user/Documents/Cursor/auto-test && rg "dismiss_popups\.yaml" flows/ pye2e/ conftest.py`
Expected: 无输出（确认未被引用）

- [ ] **Step 2: 删除文件**

```bash
git rm flows/common/dismiss_popups.yaml
```

- [ ] **Step 3: Commit**

```bash
git commit -m "cleanup: remove unused dismiss_popups.yaml (dead code)"
```

---

## Task 7: 集成验证

**Files:** 无新改动，纯验证

- [ ] **Step 1: 全量 import 验证**

Run:
```bash
cd /Users/user/Documents/Cursor/auto-test && python -c "
from pye2e.lib.popup_rules import POPUP_ACTIONS, TEXT_FALLBACK_ACTIONS, H5_CLOSE_CHAIN
from pye2e.lib.popup_handler import PopupHandler
from pye2e.lib.maestro import Maestro, _SourceCache
from pye2e.lib.case_helpers import dismiss_popups, handle_all_popups, close_h5_popup
import conftest
print('All imports OK')
"
```
Expected: `All imports OK`

- [ ] **Step 2: 在真机上运行一个现有 auth case 验证回归**

Run: `./scripts/run_e2e.sh pye2e/tests/auth/test_login_phone.py`
Expected: PASS（登录流程中弹窗处理正常）

- [ ] **Step 3: 检查报告日志中的 popup 处理记录**

查看 `reports/<latest>/` 目录下的日志，确认有 `dismissed popup:` 或 `dismissed system popup` 日志输出。

- [ ] **Step 4: Commit**（如果 Step 2 需要修复任何问题）
