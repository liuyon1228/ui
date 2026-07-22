# 移动端自动化测试 (Maestro)

基于 [Maestro](https://maestro.dev) + [maestro-runner](https://github.com/devicelab-dev/maestro-runner) 构建的移动端自动化测试项目，支持 **iOS 真机/模拟器** 和 **Android 真机/模拟器**。

## 技术选型

| 维度 | Maestro | Appium | 原生(Espresso/XCUITest) |
|------|---------|--------|------------------------|
| 速度 | ⚡ 快 | 🐌 慢 | ⚡⚡ 最快 |
| 上手成本 | 极低 (YAML) | 高 (代码) | 中等 |
| 跨平台 | iOS + Android + Web | iOS + Android | 单平台 |
| 稳定性 | < 1% flaky | 10-15% flaky | 1-5% flaky |
| 动态内容 | 内置智能等待 | 需手动处理 | 需手动处理 |
| 配置下发测试 | 条件分支 + 变量 | 需编码 | 需编码 |

**选择 Maestro 的理由**: 速度快、YAML 编写零代码门槛、内置智能等待机制完美应对动态下发配置场景、flaky rate 极低。

## 项目结构

```
sc-ios-auto-test/
├── .env / .env.example     # 环境变量（含 TEST_PHONE / TEST_PASSWORD）
├── pytest.ini              # 权威 pytest 配置（YAML + Python 统一收集）
├── conftest.py             # YAML 自动发现、Maestro fixture、报告归档
├── sc                      # 快捷 CLI：./sc start | run | report
├── config.yaml             # Maestro 全局 tag 定义
├── AGENTS.md               # Agent 入口文档
├── bin/maestro-runner      # 内置真机执行引擎
├── scripts/                # 运行脚本
│   ├── run_e2e.sh          # 主入口（serve + pytest）
│   ├── run_pytest.sh       # 复用 serve 跑单用例
│   ├── start_recording.sh  # 录制环境（serve + Recorder :3200）
│   └── open_report.sh      # 打开用例 HTML 报告
├── flows/                  # YAML 用例（pytest 自动收集 test_*.yaml）
│   ├── common/             # 可复用子流程（login、logout、goto_message_tab 等）
│   ├── login/              # 登录模块
│   ├── message/            # 消息模块
│   ├── home/               # 首页模块
│   ├── recorded/           # 录制器导出的 YAML
│   └── debug/              # 调试流程（不参与收集）
├── pye2e/                  # Python 用例与共享库
│   ├── lib/                # maestro.py、case_helpers、report_utils 等
│   ├── tests/              # Python 用例（auth/、recorded/）
│   └── templates/          # 图像模板
├── recorder/               # Case Recorder Web 控制台
├── server/                 # UI 解析 + OCR FastAPI（:3100）
├── drivers/                # WDA / Android 驱动
├── docs/                   # 操作手册（推荐从 e2e-operations.md 开始）
├── reports/cases/          # 按用例归档的 HTML 报告（git ignored）
└── .cursor/skills/         # Agent Skills
```

> **注意**：`pye2e/pytest.ini` 已废弃，请始终从项目根目录使用根目录 `pytest.ini`。

## 环境依赖

| 依赖 | 版本 | 用途 |
|------|------|------|
| Java (OpenJDK) | >= 17 | Maestro 运行时 |
| Maestro CLI | >= 2.5 | 测试执行引擎 (模拟器) |
| maestro-runner | >= 1.1 | 真机测试引擎 (iOS/Android 真机) |
| Python | >= 3.10 | UI 解析 + OCR Server 运行时 |
| Xcode | 最新 | iOS 模拟器 & 真机 |
| Android SDK (可选) | 最新 | Android 测试 |

## 快速开始

### 1. 安装依赖

```bash
# 安装 Java 17
brew install openjdk@17
export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
export PATH="/opt/homebrew/opt/openjdk@17/bin:$PATH"

# 安装 Maestro CLI (模拟器测试)
curl -fsSL "https://get.maestro.mobile.dev" | bash
export PATH="$PATH:$HOME/.maestro/bin"

# maestro-runner 已内置在工程 bin/ 目录中，无需额外安装
export PATH="$(pwd)/bin:$PATH"

# 安装 Python 依赖 (UI 解析 + OCR Server)
cd server && pip install -r requirements.txt && cd ..

# 验证
java -version              # 应显示 17.x
maestro --version          # 应显示 2.5+
maestro-runner --version   # 应显示 1.1+
python3 --version          # 应显示 3.10+
```

### 2. 配置环境

```bash
cp .env.example .env
# 编辑 .env：APP_ID、APPLE_TEAM_ID、登录用例还需 TEST_PHONE / TEST_PASSWORD
```

日常快捷命令：

```bash
./sc start                              # 启动录制环境
./sc run test_message_gift_panel_display  # 跑用例（自动解析 .py 或 flows/**/*.yaml）
./sc report test_message_gift_panel_display
```

### 3. 启动模拟器/设备

```bash
# iOS 模拟器
open -a Simulator

# iOS 真机: USB 连接 iPhone 即可，maestro-runner 自动识别

# Android: 启动模拟器或连接真机
adb devices
```

### 4. 运行测试

> **默认使用 iOS 真机运行**：请通过 USB 连接 iPhone，并在 `.env` 中配置 `APPLE_TEAM_ID`。
> **Android 运行**：使用 `--platform=android`，详见 [docs/android-setup.md](docs/android-setup.md)。

```bash
# === 真机 E2E 测试 (推荐，默认方式) ===
# 统一入口：maestro-runner serve + pytest 调度 YAML flows 和 Python cases

# 跑全部 (YAML + Python) — iOS 默认
./scripts/run_e2e.sh

# Android 真机/模拟器
./scripts/run_e2e.sh --platform=android
./scripts/run_e2e.sh --platform=android -m smoke

# 按 marker/tag 过滤（如只跑冒烟测试）
./scripts/run_e2e.sh -m smoke

# 只跑指定模块
./scripts/run_e2e.sh flows/login                    # 登录模块 YAML flows
./scripts/run_e2e.sh pye2e/tests/auth/              # 登录模块 Python cases
./scripts/run_e2e.sh flows/login pye2e/tests/auth/  # 两者一起跑

# 指定 Team ID（覆盖 .env 中的配置）
./scripts/run_e2e.sh --team-id=YOUR_APPLE_TEAM_ID

# 组合使用
./scripts/run_e2e.sh --team-id=XXX -m smoke

# === 其他运行方式 ===

# iOS 真机冒烟测试（旧脚本，仅 YAML）
./scripts/run_smoke_real_device.sh --team-id YOUR_APPLE_TEAM_ID

# 直接使用 maestro-runner
maestro-runner --platform ios --team-id YOUR_TEAM_ID test --env .env flows/

# 模拟器测试 (使用 maestro CLI，无需真机)
maestro test --env .env flows/static/test_splash_screen.yaml
```

### 5. 交互式调试 (Maestro Studio)

```bash
# 仅支持 iOS 模拟器，真机 driver 构建存在兼容性问题
maestro studio
# 浏览器打开后可以实时查看设备画面，交互式编写测试
```

> **注意**: 当前 Maestro CLI 2.5.x 的 `maestro studio` 不支持 iOS 真机连接（内置 driver 构建失败），
> 真机调试请直接使用 `maestro-runner` 执行单个 flow 并查看截图和报告。

## 测试分类 (Tags)

| Tag | 说明 | 使用场景 |
|-----|------|---------|
| `smoke` | 冒烟测试 | 每次提交/MR 必跑 |
| `static` | 静态页面 | 验证固定 UI 布局（无网络依赖） |
| `dynamic` | 动态内容 | 验证网络请求、配置下发 |
| `full` | 全量回归 | 版本发布前 |
| `util` | 工具流程 | 不直接运行，被其他流程引用 |

```bash
# 按 tag 筛选运行
maestro test --env .env --include-tags smoke flows/
maestro test --env .env --include-tags dynamic flows/
maestro test --env .env --exclude-tags util flows/
```

## 动态配置下发测试方案

Maestro 通过以下机制支持动态下发配置的测试:

### 智能等待
```yaml
# 不用 sleep，用断言等待
- extendedWaitUntil:
    visible:
      id: "dynamic_content"
    timeout: 30000
```

### 条件分支
```yaml
# 根据运行时 UI 状态走不同分支 (适配 A/B 实验)
- runFlow:
    when:
      visible: "实验组A的元素"
    commands:
      - takeScreenshot: "group_a"
```

### 环境变量参数化
```bash
# 同一套用例，切换环境配置
maestro test -e APP_ID_IOS=com.prod.app -e TEST_ENV=production flows/
```

## CI/CD 集成

### GitHub Actions 示例

```yaml
# .github/workflows/ui-test.yml
name: UI Tests
on: [pull_request]
jobs:
  test:
    runs-on: macos-latest
    steps:
      - uses: actions/checkout@v4
      - uses: mobile-dev-inc/action-maestro-cloud@v2
        with:
          api-key: ${{ secrets.MAESTRO_CLOUD_API_KEY }}
          app-file: path/to/your.app
          workspace: flows/
          include-tags: smoke
```

## UI 解析 + OCR

提供两大核心能力，支持 **两种调用方式**：

1. **UI 状态解析**：解析 WDA XML 层级，返回结构化的页面/弹窗状态
2. **OCR 截图识别**：对 WDA 截图进行 PaddleOCR 文字识别，返回文字位置坐标（用于系统弹窗等 WDA 无法获取的 UI 元素）

### 调用方式

| 场景 | 调用方式 | 说明 |
|------|---------|------|
| **Python case** | `m.check_ui()` / `m.ocr_find("文字")` | 直接调用 `pye2e/lib/` 模块，不走 HTTP |
| **YAML flow** | `runScript: check_ui.js` / `ocr_find.js` | 通过 HTTP 访问 UI Server (:3100) |

### 架构

```
Python case → m.check_ui()  → maestro-runner /source  → pye2e/lib/ui_parser.py
Python case → m.ocr_find()  → maestro-runner /screenshot → pye2e/lib/ocr.py (PaddleOCR)

YAML flow → check_ui.js → GET /check → FastAPI (:3100) → WDA /source → XML 解析
YAML flow → ocr_find.js → GET /ocr  → FastAPI (:3100) → WDA /screenshot → PaddleOCR
```

### Python case 用法

```python
# UI 语义解析
ui = m.check_ui()
page_name = ui["page"]["name"]   # "home" / "login_page" / ...
has_popup = ui["popups"]["list"]  # "novice_task,popup_close" / ""

# OCR 文字查找（处理系统弹窗等 WDA 无法定位的元素）
result = m.ocr_find("登录")
if result["found"]:
    m.tap(point=result["point"])   # e.g. "50%,90%"

# OCR 获取所有文字
items = m.ocr_all()
for it in items:
    print(f"{it['text']} @ ({it['center_x_pct']}%, {it['center_y_pct']}%)")
```

### UI Server（仅 YAML flow 需要）

Python FastAPI Server 端口 3100，供 YAML flow 中的 JS 脚本通过 HTTP 调用。

| 路由 | 说明 |
|------|------|
| `GET /health` | 健康检查，返回 `{"status":"ok"}` |
| `GET /check?wdaPort=8432` | 解析 WDA UI 层级，返回 page + popups JSON |
| `GET /elements?wdaPort=8432` | 返回所有可见元素列表 (调试用) |
| `GET /ocr?wdaPort=8432&text=登录` | WDA 截图 → OCR 识别 → 返回目标文字坐标 |

**自动启动 (推荐)**：运行 `./scripts/run_e2e.sh` 时会自动启停 Server。

**手动启动 (调试用)**：

```bash
cd server && uvicorn app.main:app --host 0.0.0.0 --port 3100
```

### iOS WebView 与 H5 弹窗

iOS 上 WDA **无法查找 WebView 内 DOM 元素**，`css=` 语法不可靠（禁止使用）。操作 WebView 内容用：原生 ID（`h5_popup_close_btn`）→ OCR 文字定位 → 坐标兜底。详细降级策略和代码示例见 SKILL.md 的「iOS WebView 元素查找与 H5 弹窗关闭」章节。

### iOS accessibilityIdentifier 与 WDA 识别规则

`accessibilityIdentifier` 映射到 WDA XML 的 `name` 属性。UIButton/UILabel/VC.view 直接设置即可被 WDA 识别，但 `CYLTabBarController` 需要特殊处理（在 `viewDidLayoutSubviews` 中遍历子视图设置）。

完整的 ID 列表、WDA 识别规则、CYLTabBarController 方案、编译安装流程详见 [.cursor/skills/e2e-test-dev/reference.md](.cursor/skills/e2e-test-dev/reference.md)。

> **注意**：maestro-runner 的 `tap(id=xxx)` 使用 `name CONTAINS` 匹配（非精确匹配），ID 命名必须确保互不包含。

### 新增页面模块

页面定义在两个位置（需同步更新）：
- `server/app/pages/` — UI Server 用（YAML flow）
- `pye2e/lib/ui_parser.py` 中的 `_ALL_PAGES` — Python case 用

## iOS 真机测试说明

Maestro 原生不支持 iOS 物理设备，本项目通过 [maestro-runner](https://github.com/devicelab-dev/maestro-runner) 解决。

**maestro-runner 本地源码路径**: `/Users/user/Documents/Cursor/maestro-runner-dev`

| 特性 | Maestro CLI | maestro-runner |
|------|-------------|----------------|
| iOS 模拟器 | 支持 | 支持 |
| iOS 真机 | 不支持 | 支持 |
| Android 真机 | 支持 | 支持 |
| 性能 | 基准 | 3.6x 更快, 14x 更少内存 |
| YAML 兼容 | - | 100% 兼容 Maestro YAML |
| 运行时 | JVM (Java 17) | Go (无需 JVM) |

**iOS 真机测试前置条件:**
1. iPhone 通过 USB 连接 Mac
2. Apple Developer Team ID（用于 WDA 签名）
3. 设备已信任当前 Mac

```bash
# 首次使用需提供 Team ID
maestro-runner --platform ios --team-id YOUR_TEAM_ID test --env .env flows/
```

## 编写新测试

1. 在对应功能模块目录下新建 YAML 文件（如 `flows/login/`、`flows/home/`）
2. 设置 `appId` 和合适的 `tags`（`smoke`/`static`/`dynamic`/`full`）
3. 使用 `runFlow` 引用公共流程（如 `../common/login.yaml`）
4. 使用 `maestro studio` 交互式查找元素 ID
5. 运行 `maestro test --env .env your_flow.yaml` 验证
6. 真机验证: `maestro-runner --platform ios test --env .env your_flow.yaml`
