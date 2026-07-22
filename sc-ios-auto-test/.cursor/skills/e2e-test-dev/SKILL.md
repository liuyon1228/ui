---
name: e2e-test-dev
description: >-
  开发、调试、运行 SoulChill 移动端 E2E 自动化测试用例（YAML flow 和 Python case）。
  当用户提到"写 case"、"新建测试"、"跑 case"、"运行测试"、"调试 case"、"测试失败"、
  "YAML flow"、"Python case"、"run_e2e"、"maestro"、"真机测试"时触发。
  也应在用户讨论 accessibility ID、WDA、自动化测试、UI 测试、回归测试、冒烟测试、
  iOS 真机操作、pytest fixture、截图验证、弹窗处理、OCR 识别、测试报告、
  录制 case、元素定位、手机验证码、登录注销流程测试、CASE_SCREENSHOTS、
  录屏报告、./sc run、open_report 时使用——即使用户没有明确说"E2E"，
  只要涉及在真机上验证 App 行为或编写自动化测试脚本，都应当读取此 Skill。
---

# SoulChill E2E 自动化测试开发指南

> 基于 maestro-runner serve + pytest 的统一 E2E 测试框架。
> 默认 iOS 真机运行，iPhone 通过 USB 连接 Mac。
> App: `live.soulchill.ios` | Python: 3.12 (conda)，命令用 `python` 非 `python3`
>
> **核心摘要（会话压缩后仍需记住）**：
> - 正式运行测试必须用 `./scripts/run_e2e.sh`
> - maestro-runner 用 CONTAINS 匹配 ID，命名避免子串冲突（`tab_profile` 非 `tab_me`）
> - "在 demos 中验证" = 最小 iOS 原型 App + 验证脚本
> - 公共函数：`logout_from_home(m)`、`_tap_tab_me(m)`、`_tap_settings(m)`、`PopupHandler(m).dismiss_all()`
> - Tab ID：`tab_home/tab_live/tab_feed/tab_message/tab_profile`（全部已验证有效）
> - 截图/录屏：`CASE_SCREENSHOTS` / `CASE_RECORDING`，见 [e2e-case-media](../e2e-case-media/SKILL.md)
> - 日常 `./sc`：见 [e2e-recorder-ops](../e2e-recorder-ops/SKILL.md)
> - 详细 ID 参考见 [reference.md](reference.md)

## 工程结构速览

```
auto-test/
├── conftest.py            # 根级 conftest：YAML 自动发现、Maestro fixture、报告集成
├── pytest.ini             # testpaths = pye2e/tests flows
├── .env                   # APP_ID、APPLE_TEAM_ID、WDA_PORT 等
├── flows/                 # YAML 测试用例
│   ├── common/            # 可复用子流程 (tag: util，不被直接收集)
│   │   ├── launch_app.yaml / logout.yaml / delete_account.yaml ...
│   │   ├── check_ui.js / ocr_find.js / get_sms_code.js ...
│   │   └── dismiss_popup.yaml / handle_page.yaml ...
│   ├── login/             # 登录模块 (order=10)
│   ├── home/              # 首页模块 (order=30)
│   ├── config_test/       # 配置下发 (order=50)
│   └── account/           # 账号模块 (order=80)
├── pye2e/                 # Python 测试用例
│   ├── lib/
│   │   ├── maestro.py     # Maestro Python SDK (含 check_ui / ocr_find / _SourceCache)
│   │   ├── popup_handler.py # 统一弹窗处理器 (PopupHandler 类)
│   │   ├── popup_rules.py # 弹窗规则单一数据源 (POPUP_ACTIONS / TEMPLATE_CLOSE_BUTTONS 等)
│   │   ├── template_match.py # OpenCV 模板匹配 (1x 归一化 + 灰度匹配)
│   │   ├── case_helpers.py # case 公共函数 (状态检测 / 弹窗代理 / 登录注销)
│   │   ├── ui_parser.py   # WDA XML 语义解析 (页面/弹窗识别)
│   │   └── ocr.py         # PaddleOCR 截图文字识别 (含 MAX_OCR_WIDTH=750 缩图)
│   ├── templates/          # OpenCV 模板图片 (@2x/@3x 关闭按钮等)
│   └── tests/
│       ├── auth/          # 认证模块
│       │   ├── conftest.py
│       │   ├── test_login_phone.py
│       │   ├── test_apple_login_then_delete.py   # Apple 登录（系统弹窗 OCR）
│       │   ├── test_google_login_then_delete.py  # Google 登录（WebView OCR）
│       │   └── test_snapchat_login_then_delete.py # Snapchat 登录（跨 App SDK）
│       └── recorded/      # 录制生成的测试
│           ├── test_phone_register_recorded.py   # 手机号注册全流程（状态机模式）
│           └── test_recorded.py                  # 纯线性录制 case
├── scripts/
│   └── run_e2e.sh         # 统一入口脚本
└── server/                # UI 解析 + OCR Server (FastAPI, 端口 3100)
```

## 一、编写 YAML Flow

### 文件命名与存放

- 放在 `flows/<模块>/` 下，文件名必须以 `test_` 开头、`.yaml` 结尾
- `flows/common/` 存放可复用子流程，tag 设为 `util`，不会被 pytest 收集

### YAML 头部模板

```yaml
appId: ${APP_ID_IOS}
tags:
  - smoke        # 可选: smoke / static / dynamic / full
order: 10        # 可选: 执行优先级，数字越小越先跑
---
# 用例标题
# 前置条件说明
```

- `tags` 映射为 pytest marker，可通过 `-m smoke` 过滤
- `order` 可选，默认按模块目录优先级：login=10, home=30, config_test=50, account=80

### 常用命令参考

| 命令 | 示例 |
|------|------|
| 启动 App | `- launchApp: { appId: ${APP_ID_IOS} }` |
| 停止 App | `- stopApp: { appId: ${APP_ID_IOS} }` |
| 点击文字 | `- tapOn: "登录"` |
| 点击 ID | `- tapOn: { id: "login_phone_button" }` |
| 点击坐标 | `- tapOn: { point: "50%,90%" }` |
| 输入文本 | `- inputText: "9873216542"` |
| 等待出现 | `- extendedWaitUntil: { visible: "星球", timeout: 15000 }` |
| 等待 ID 出现 | `- extendedWaitUntil: { visible: { id: "xxx" }, timeout: 10000 }` |
| 断言可见 | `- assertVisible: { id: "login_phone_title" }` |
| 截图 | `- takeScreenshot: "step_name"` |
| 条件分支 | `- runFlow: { when: { visible: "文字" }, commands: [...] }` |
| 引用子流程 | `- runFlow: ../common/logout.yaml` |
| JS 脚本 | `- runScript: ../common/check_ui.js` |
| JS + 参数 | `- runScript: { file: ../common/ocr_find.js, env: { OCR_TEXT: "登录" } }` |
| 使用输出 | `- tapOn: { point: "${output.x},${output.y}" }` |
| 循环 | `- repeat: { times: 5, commands: [...] }` |

### `runScript` 与 `output` 变量

JS 脚本通过 `output` 返回结果，YAML 中用 `${output.xxx}` 引用。`output` 只绑定到全局变量，不支持自定义变量名。调试用 `evalScript` 打印。

```yaml
- runScript:
    file: ../common/get_sms_code.js
    env:
      SMS_PHONE: "966-9873216542"
- assertTrue: ${output.success}
- inputText: ${output.code}
```

### 弹窗处理架构（PopupHandler）

弹窗处理由 `popup_rules.py`（规则数据）+ `popup_handler.py`（执行逻辑）组成：

**规则层（`popup_rules.py`）** — 单一数据源：
- `TEMPLATE_CLOSE_BUTTONS`：OpenCV 模板匹配规则（图片文件名 + 可选 ROI）
- `POPUP_ACTIONS`：check_ui 弹窗规则（弹窗字段 → 点击 ID/text）
- `TEXT_FALLBACK_ACTIONS`：文字兜底规则（check_ui 未命中时 is_visible 匹配）
- `H5_CLOSE_CHAIN`：H5/WebView 弹窗三级降级关闭链（ID → OCR → 坐标）
- `SYSTEM_POPUP_KEYWORDS`：系统弹窗 OCR 关键词（多语言）
- `OCR_FALLBACK_KEYWORDS`：全屏 OCR 兜底关键词

**执行层（`popup_handler.py`）** — `PopupHandler` 类：

```python
from lib.popup_handler import PopupHandler

ph = PopupHandler(m)
ph.dismiss_one()               # 尝试关一个弹窗，返回 bool
ph.dismiss_all(max_rounds=5)   # 循环关闭所有弹窗（含停滞检测），返回关闭数量
ph.close_h5()                  # H5 弹窗三级降级关闭
ph.dismiss_system()            # 系统弹窗 OCR 关闭
```

**dismiss_one 执行链**：`_dismiss_by_template()` → `source()` → `_dismiss_system_ocr()` → `_dismiss_by_rules()` → `_dismiss_by_text_fallback()` → `_dismiss_ocr_fallback()`

**dismiss_all 停滞检测**：连续两轮 UI XML 相同则判定无进展，提前终止。

**OpenCV 模板匹配（`template_match.py`）**：

`_dismiss_by_template()` 排在 dismiss_one 执行链最前面，截图一次(~0.3s) + 匹配所有模板(~5ms/个)，总计约 40ms 即可完成图形化按钮识别。

```python
# pye2e/lib/template_match.py — 核心逻辑
# 策略: 截图(3x) 和 模板(@2x) 都归一化到 1x 后灰度匹配
# 阈值: 0.87 (低于此值判定为未命中)
from lib.template_match import find_template
result = find_template(screenshot_bytes, "close_discount_gift_pop@2x.png")
# → {"found": True, "point": "83.6%,32.4%", "confidence": 0.935}
```

模板文件存放在 `pye2e/templates/`，命名含 `@2x`/`@3x` 后缀标注资源倍率。

**当前模板列表**（`popup_rules.py` → `TEMPLATE_CLOSE_BUTTONS`）：

| 模板文件 | 用途 | 实测置信度 |
|---------|------|-----------|
| `close_discount_gift_pop@2x.png` | 金色 × 折扣礼包弹窗 | 0.935 |
| `planet_novice_task_close_icon@2x.png` | 新手任务关闭按钮 | — |
| `profile_modify_avatar_close@2x.png` | "去完善"弹窗灰白 × | — |
| `room_setting_close@2x.png` | 房间信息/通用深灰 × | 0.749(未达阈值) |

**添加新模板**：从 iOS 源码 xcassets 中获取 @2x 图片 → 复制到 `pye2e/templates/` → 在 `popup_rules.py` 的 `TEMPLATE_CLOSE_BUTTONS` 中添加条目。

**case_helpers.py 中的弹窗函数已改为代理模式**（保持向后兼容）：
- `dismiss_popups(m)` → `PopupHandler(m).dismiss_one()`
- `handle_all_popups(m)` → `PopupHandler(m).dismiss_all()`
- `close_h5_popup(m)` → `PopupHandler(m).close_h5()`

**conftest.py 的 `app` fixture** 使用 `PopupHandler(m).dismiss_all()` 清理启动弹窗。

**maestro.py 内置自动弹窗关闭**：SDK 层 `_dismiss_one_popup()` 委托给 `PopupHandler`。

### 处理系统弹窗（WDA 无法定位的元素）

系统弹窗（Apple 登录、权限请求等）运行在 SpringBoard 进程，WDA 只能控制 App 进程内元素。
`check_ui.js` 也看不到系统层 UI，此时 App 的 `Application` 节点甚至可能 `visible="false"`。

```yaml
# 使用 OCR 定位 + 动态坐标点击
- runScript:
    file: ../common/ocr_find.js
    env:
      OCR_TEXT: "登录"
- tapOn:
    point: "${output.x},${output.y}"
```

### iOS WebView 元素查找与 H5 弹窗关闭

**iOS WDA 无法查找 WebView 内 DOM 元素**。`css=` 语法在 iOS 上不可靠（不存在的元素也"成功"点击），**禁止依赖 CSS selector 定位**。

**操作 WebView 内元素的正确方式：**

| 方式 | 示例 | 适用场景 |
|------|------|---------|
| 原生 ID | `m.tap(id="h5_popup_close_btn")` | 关闭按钮在原生层（首选） |
| OCR | `m.ocr_find("文字")` + `m.tap(point=...)` | 按钮纯 H5 实现 |
| 坐标兜底 | `m.tap(point="92%,19%")` | 固定位置按钮 |

> 判断原生/H5：`maestro-runner.log` 中 WDA element 返回 200=原生可定位，404=需 OCR/坐标。
> 让 H5 元素被 WDA 识别：前端添加 `role="button" aria-label="xxx"`。
> 验证 Demo：`demos/test_css_selector_ios.py` + `demos/WebViewDemo/`

**H5 弹窗三级降级关闭**（`H5_CLOSE_CHAIN`）：原生 `h5_popup_close_btn` → OCR "×" → 坐标 `92%,19%`。使用 `PopupHandler(m).close_h5()` 调用。

### case 状态隔离（防雪崩）

每个 case 必须假定**非干净态**，不能依赖上一个 case 的结果：

- YAML flow 开头加 `stopApp` + `launchApp`，然后处理弹窗和状态检测
- 需要登录页的 case：先检查是否已登录，已登录则走 `logout.yaml`
- 使用 `repeat` + `dismiss_popup.yaml` + `handle_page.yaml` 清理遮挡
- 全屏 WebView（如活动页）可能遮挡「星球」等底部 Tab，需关闭对应控件

**测试数据隔离**：不同 case **严禁共用同一个测试手机号**。共用手机号的 case 在全量运行中会因顺序依赖互相影响（前一个 case 注销后，后一个 case 的注册流程可能不同）。即使单独运行通过，全量运行也可能失败。

**已登录状态识别**：App 启动后可能停留在任意已登录 tab 页面，不仅仅是首页。使用 `_LOGGED_IN_PAGES`（`case_helpers.py`）常量判断：

```python
from lib.case_helpers import _LOGGED_IN_PAGES
# _LOGGED_IN_PAGES = frozenset({"home", "live_list", "feed", "message"})

ui = m.check_ui()
page = ui["page"]["name"]
if page in _LOGGED_IN_PAGES:
    # 已登录，可执行 logout 等操作
```

```yaml
# 标准开头模式
- stopApp: { appId: ${APP_ID_IOS} }
- launchApp: { appId: ${APP_ID_IOS} }
- extendedWaitUntil: { visible: "SoulChill", timeout: 15000 }
- runFlow:
    when:
      visible: "星球"
    file: ../common/logout.yaml
- extendedWaitUntil:
    visible: { id: "login_phone_button" }
    timeout: 15000
```

### `check_ui.js` 与 WDA XML 注意事项

- 同一 `name` 属性可能匹配到多个 XML 节点，第一个可能 `visible="false"`
- 判断可见性时，必须确认匹配到的节点自身 `visible="true"`
- 以真实的 WDA hierarchy 校准 selector，不要猜测属性名

### 可复用子流程

`flows/common/` 下的子流程（tag=util，不被 pytest 收集）：
`launch_app/logout/delete_account/dismiss_popup(s)/handle_page/ensure_login_page.yaml`、
`check_ui.js/ocr_find.js/get_sms_code.js/sleep.js`

### 测试手机验证码 API

```python
import requests
resp = requests.get("https://fproject.immomo.com/inner/admin/why/getSmsVerifyCode?phone=966-9873216542")
code = resp.json()["data"]["code"]
```

YAML flow 用 `get_sms_code.js`：`env: { SMS_PHONE: "966-9873216542" }` → `output.code`

## 二、编写 Python Case

### 文件命名与 Fixture

- 放在 `pye2e/tests/<模块>/test_*.py`，每个模块可有 `conftest.py`
- Fixture `m`（session 级 Maestro 客户端）、`app`（function 级，重启 App + 关弹窗，返回 `m`）

### Python Case 模板

```python
"""模块功能说明。"""

import time
import pytest

APP_ID = "live.soulchill.ios"

@pytest.mark.auth
@pytest.mark.order(10)
def test_example(app):
    """用例描述。"""
    m = app  # app fixture 已重启 App 并关闭弹窗

    m.tap(id="some_button")
    m.wait_for("目标文字", timeout=15000)
    m.assert_visible(id="target_element")
    m.report_screenshot(label="step_done")
```

### Maestro Python SDK 常用方法

```python
m.launch_app(app_id)           # 启动 App
m.stop_app(app_id)             # 停止 App
m.tap("文字")                  # 点击文字
m.tap(id="element_id")         # 点击 ID
m.tap(point="50%,90%")         # 点击坐标
m.long_press("文字")           # 长按
m.input_text("hello")          # 输入文本
m.erase_text(10)               # 删除字符
m.swipe(direction="UP")        # 滑动
m.scroll("DOWN")               # 滚动
m.back()                       # 返回
m.is_visible("文字")           # 检查可见性 → bool
m.is_visible(id="xxx")         # 检查 ID 可见性
m.wait_for("文字", timeout=15000)  # 等待出现（超时抛异常）
m.assert_visible(id="xxx")     # 断言可见
m.assert_not_visible("文字")   # 断言不可见
m.screenshot(save_to="a.png")  # 本地截图
m.report_screenshot(label="x") # 报告截图（写入报告）
m.run_flow("/abs/path.yaml", env={})  # 执行 YAML flow
m.source()                     # 获取 UI 层级 XML

# UI 解析 & OCR（直接调用，不走 HTTP Server）
m.check_ui()                   # WDA XML 语义解析 → 页面/弹窗
m.ocr_find("登录")              # 截图 OCR → 文字坐标（用于系统弹窗）
m.ocr_find("文字", region=(70,0,100,100))  # region=(y_start%, x_start%, y_end%, x_end%)
m.ocr_all()                    # 截图 OCR → 所有文字列表
```

### UI 解析 & OCR（Python case 专用）

Python case 中可直接调用 `m.check_ui()` 和 `m.ocr_find()`，不需要启动 UI Server：

```python
# 智能页面检测
ui = m.check_ui()
if ui["page"]["name"] == "login_page":
    m.tap(id="login_phone_button")

# 弹窗检测
if ui["popups"]["list"]:
    # 有弹窗需要处理
    if ui["popups"].get("hasNoviceTask"):
        m.tap(id="planet novice task close icon")

# OCR 处理系统弹窗（WDA 无法定位的 SpringBoard 元素）
result = m.ocr_find("继续")
if result["found"]:
    m.tap(point=result["point"])
```

> **注意**：YAML flow 通过 `runScript: check_ui.js` / `ocr_find.js` 走 HTTP UI Server (:3100)。新增页面定义需同步更新 `server/app/pages/` 和 `pye2e/lib/ui_parser.py`。
> Server 架构和路由表详见 README.md「UI 解析 + OCR」章节。

### iOS 源码与 Accessibility ID

详见 [reference.md](reference.md)（ID 列表、WDA 识别规则、CYLTabBarController 方案等）。

**关键要点**：
- iOS 源码路径：`/Users/user/Documents/business/tmp`
- 修改 ID 后必须重新编译安装到真机，且重启 maestro-runner serve
- maestro-runner 用 `CONTAINS` 匹配 ID，**命名时确保 ID 互不包含**（如 `tab_profile` 而非 ~~`tab_me`~~）
- Tab ID（`tab_home/tab_live/tab_feed/tab_message/tab_profile`）已验证有效

### 状态机模式（推荐复杂流程使用）

对于多阶段测试（如登录→做题→首页→注销），推荐使用**状态机模式**：

```python
# 1. 检测当前状态，决定从哪个阶段开始
state = _detect_state(m)  # "login_page" / "mid_flow" / "home"

# 2. 根据状态路由到不同的流程
if state == "login_page":
    _phase_login(m, t0)     # B
    _phase_quiz(m, t0)      # C
    _phase_enter_home(m, t0) # D
elif state == "mid_flow":
    _phase_quiz(m, t0)      # C
    _phase_enter_home(m, t0) # D
elif state == "home":
    _phase_enter_home(m, t0) # D

# 3. 最终统一处理
_phase_cleanup(m, t0)       # E
```

参考实现：
- `pye2e/tests/auth/test_apple_login_then_delete.py`（Apple 登录，系统弹窗 OCR）
- `pye2e/tests/auth/test_google_login_then_delete.py`（Google 登录，WebView OCR）
- `pye2e/tests/auth/test_snapchat_login_then_delete.py`（Snapchat 登录，跨 App SDK + 重试机制 + 性能日志）

### is_visible 优先原则

- `is_visible(id=xxx)` 快（单元素查询），`check_ui()` 慢（完整 XML 解析）
- 循环中**先 is_visible 快判，兜底才 check_ui**
- 多页面共用文字（如"跳过"）时，**必须用 ID 精准区分**

### UIDatePicker 操作

通过坐标 swipe 模拟拨动。垂直中心约 55%，列位置：年份 ~80%、月份 ~20%、日期 ~50%。
向上 swipe = 值增大，向下 = 减小，每次约 1 格。示例见 `_phase_register_info`。

### 判断首页

优先用 `m.is_visible(id="home_page")`（~0.2s，语言无关），比 `m.check_ui()["page"]["name"] == "home"`（~0.8s）快 4 倍。**已验证有效**：`PlanetViewController.view.accessibilityIdentifier = "home_page"` 在 WDA 中显示为 `XCUIElementTypeOther name="home_page"`。

注意 `is_visible` 受 tab 可见性约束——仅在首页 tab 被选中时返回 True。

旧方式 `m.is_visible("星球")` 是中文文本匹配，多语言不兼容，仅作降级手段。

**优先级**：`is_visible(id="home_page")` → `check_ui()` → `is_visible("星球")`。

### Source 缓存机制（_SourceCache）

`maestro.py` 内置了 `_SourceCache`（TTL=1.5s），对 `source()` 和 `check_ui()` 的 WDA XML 结果进行短期缓存。写操作（`tap/input_text/erase_text/swipe/scroll/back`）会自动 `invalidate()` 缓存。这避免了弹窗检测等场景中对 `/source` 端点的重复请求。

### WDA 连接不稳定

maestro.py 已内置自动重试（3 次，间隔 2s）。系统弹窗期间 WDA 易 500，重试可覆盖。

## 二-B、demos 原型验证模式

验证 **iOS 层面行为**（如 accessibilityIdentifier 能否被 WDA 识别）时，不要在 SoulChill 大工程上改（编译慢、干扰多），而是在 `demos/` 创建**最小 iOS 原型 App + 配套验证脚本**来隔离验证。

**流程**：`demos/` 下建最小 Xcode 项目 → 编译安装到真机 → maestro-runner serve + 验证脚本 → 结论应用到 SoulChill

**已有原型**：`demos/WebViewDemo/` — 含 `DemoTabBarController`，用于验证 tab bar accessibilityIdentifier。

## 二-C、Case 录制控制台（推荐的新 case 开发方式）

Web 浏览器实时镜像设备画面（MJPEG 流），点击操作的同时自动录制步骤并生成 YAML / Python case。

```bash
# maestro-runner serve 自动转发 WDA MJPEG 端口 (9100)，无需额外工具
./scripts/start_recorder.sh    # 浏览器打开 http://localhost:3200
```

**流程**：Start → 在镜像上点击/悬停 → 自动识别元素 + 推荐定位策略（id > text > point） → 执行操作 → 半自动断言建议 → 录制步骤 → 实时预览代码 → Save/Copy

支持操作：tap / long_press / input / erase / swipe / scroll / back / launch / stop / wait / assert_visible。

亮点功能：鼠标悬停预览元素信息、半自动断言（操作后自动检测页面变化）、页面 ID 列表（page 级优先排序）、搜索过滤、index 参数支持。

详细使用说明、API 参考、架构见 [case-recorder.md](case-recorder.md)。

## 二-D、开发新 Case 的标准流程（AI 探索模式）

涉及未知 UI 流程的新 case，**必须先用 maestro-runner HTTP API 探索真机**，确认完整路径后再写代码。

### 流程：探索 → 总结 → 生成 → 验证

1. **确保 maestro-runner serve 在运行**（`curl -s http://localhost:9900/health`）
2. **逐步探索**：HTTP API 操作真机，每步截图分析
3. **总结路径**：整理步骤表（操作 / 定位方式 / 已知不稳定因素）
4. **生成 Python case**：参照状态机模式编写，含性能计时日志
5. **验证**：`./scripts/run_e2e.sh <case路径>` 至少通过 1 次

探索 HTTP API 速查、超时控制等详见 [workflow.md](workflow.md)。已知陷阱见 [troubleshooting.md](troubleshooting.md) 第 0 节。

### 关键原则

- **先探索后写代码**，截图是唯一事实来源
- **系统弹窗/WebView 用 OCR**，App 内原生页面用 accessibility ID
- **新增 ID 后必须通过 WDA source XML 验证**
- **ID 命名避免子串关系**（CONTAINS 匹配）
- **验证必须用 run_e2e.sh**，不能只手动 curl 探索或直接 pytest

## 二-E、用例截图与录屏

由 `pye2e/lib/case_capture.py` + `conftest.py` 实现，开关：

| 变量 | 默认 | 作用 |
|------|------|------|
| `CASE_SCREENSHOTS` | `1` | 自动 `-before` / `-after` / `-error` 截图 |
| `CASE_RECORDING` | `1` | iOS ffmpeg 录屏 → `videos/<用例名>.mp4` |

```bash
./sc run <用例名>
./sc report <用例名>    # HTTP 打开，可播录屏
CASE_SCREENSHOTS=0 ./scripts/run_e2e.sh -m smoke
```

报告详情页有「用例媒体」面板（录屏 + 截图网格）。完整说明见 [e2e-case-media](../e2e-case-media/SKILL.md) 与 [docs/case-media-guide.md](../../../docs/case-media-guide.md)。

## 三、运行测试

统一入口 `./scripts/run_e2e.sh`，自动启动 maestro-runner serve + UI Server + pytest。

```bash
./scripts/run_e2e.sh                           # 跑全部
./scripts/run_e2e.sh -m smoke                  # 按 marker 过滤
./scripts/run_e2e.sh pye2e/tests/auth/         # 跑指定模块
./scripts/run_e2e.sh pye2e/tests/auth/test_login_phone.py::test_phone_login  # 跑单个函数
```

### 探索/调试阶段：serve 已运行时直接 pytest

> **仅限探索阶段使用**。正式运行测试、验证 case 是否通过，必须使用 `./scripts/run_e2e.sh`。

```bash
MAESTRO_SERVE_URL=http://localhost:9900 PYTHONPATH=pye2e:$PYTHONPATH \
python -m pytest --rootdir=. -c pytest.ini -s -v pye2e/tests/auth/test_xxx.py
```

### maestro-runner CLI 参数顺序

`--device` 和 `--team-id` 是全局参数，必须在 `test`/`serve` 子命令之前。

## 四、maestro-runner 开发与更新

详见 [maestro-runner-dev.md](maestro-runner-dev.md)（源码 `/Users/user/Documents/Cursor/maestro-runner-dev`）。

> **反模式警告**：分析 maestro-runner 内部机制（如 serve API 返回格式、WDA 交互流程等）时，
> **必须先读 `maestro-runner-dev.md`**，源码就在本地 `/Users/user/Documents/Cursor/maestro-runner-dev`。
> 禁止跳过本地源码去网络搜索 GitHub 仓库或反编译二进制——这会浪费大量 token 且信息不全。

## 五、常见问题排查

详见 [troubleshooting.md](troubleshooting.md)。

### 快速对照表

| 现象 | 解决方案 |
|------|----------|
| `no device found` | USB 连接 + 信任；`--device=UDID` 指定设备 |
| `error code:3` | WDA 断连，等 5-10s 自恢复；严重时重启 serve |
| `address already in use` | `lsof -i :8432,:9900,:3100` 找 PID → `kill` |
| `wait_for timed out` | 检查 id/text 是否正确、App 状态是否符合前置条件 |
| 系统弹窗无法点击 | `PopupHandler(m).dismiss_system()` 或 `ocr_find` + 动态坐标 |
| case 雪崩 | 每个 case 用 `stopApp` + `launchApp` 开头 |
| 全量运行失败但单独通过 | 检查是否共用了测试手机号，case 间数据隔离问题 |
| 已登录但不在首页 | 用 `_LOGGED_IN_PAGES` 识别所有已登录 tab 页面 |

报告路径 `reports/<timestamp>/report.html`，用 `open` 打开。
