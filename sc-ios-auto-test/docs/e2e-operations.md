# E2E 自动化操作手册

> 项目根目录：`sc-ios-auto-test`  
> 支持 **iOS** 与 **Android** 双平台，基于 maestro-runner + pytest。

---

## 目录

1. [快速开始](#1-快速开始)
2. [首次环境搭建](#2-首次环境搭建)
3. [配置 .env](#3-配置-env)
4. [运行用例](#4-运行用例)
5. [用例截图与录屏报告](#5-用例截图与录屏报告)
6. [录制用例](#6-录制用例)
7. [平台用例规范](#7-平台用例规范)
8. [冒烟验证](#8-冒烟验证)
9. [故障排查](#9-故障排查)
10. [相关文档](#10-相关文档)

---

## 1. 快速开始

所有命令均在项目根目录执行：

```bash
cd sc-ios-auto-test
```

### iOS（默认）

```bash
# 运行 smoke 用例
./scripts/run_e2e.sh -m smoke

# 启动录制
./scripts/start_recording.sh
open http://localhost:3200
```

### Android

```bash
# 首次：安装 UIAutomator2 驱动（约 19MB）
./scripts/install_android_drivers.sh

# 确认设备已连接
adb devices

# 运行 smoke 用例
./scripts/run_e2e.sh --platform=android -m smoke

# 启动录制
./scripts/start_recording.sh --platform android
open http://localhost:3200
```

---

## 2. 首次环境搭建

### 2.1 通用依赖

| 依赖 | 用途 |
|------|------|
| Java 17+ | maestro-runner 运行时 |
| Python 3.10+ | pytest / UI Server |
| `./bin/maestro-runner` | 项目内置，无需单独安装 |

```bash
./bin/maestro-runner --version
```

### 2.2 iOS 专属

| 依赖 | 用途 |
|------|------|
| Xcode + 真机/模拟器 | 设备连接 |
| Apple Developer Team ID | 真机签名 |
| 已安装 SoulChill iOS App | 包名 `live.soulchill.ios` |

**操作步骤：**

1. iPhone 通过 USB 连接 Mac，手机上点击「信任此电脑」
2. 复制环境模板：`cp .env.example .env`
3. 填写 `.env` 中的 `APPLE_TEAM_ID`、`IOS_DEVICE_UDID` 等（见 [§3](#3-配置-env)）
4. 验证设备：`xcrun xctrace list devices` 或 Xcode → Window → Devices

### 2.3 Android 专属

| 依赖 | 用途 |
|------|------|
| Android SDK + adb | 设备连接 |
| 已安装 SoulChill Android App | 包名 `com.live.soulchill` |

**操作步骤：**

1. 安装 Android SDK，确保 `adb` 在 PATH 中
2. 手机开启 USB 调试，或启动 Android 模拟器
3. **安装 maestro-runner Android 驱动（首次必做）：**

   ```bash
   ./scripts/install_android_drivers.sh
   ```

   > `run_e2e.sh --platform=android` 和 `start_recording.sh --platform android` 也会自动检测并安装。

4. 验证设备：

   ```bash
   adb devices
   # 应看到 serial，状态为 device
   ```

5. 复制环境模板并填写 Android 相关项（见 [§3](#3-配置-env)）

---

## 3. 配置 .env

```bash
cp .env.example .env
```

| 变量 | iOS | Android | 说明 |
|------|-----|---------|------|
| `APP_ID_IOS` | 必填 | — | `live.soulchill.ios` |
| `APP_ID_ANDROID` | — | 必填 | `com.live.soulchill` |
| `MAESTRO_PLATFORM` | 可选 | 可选 | `ios` / `android`；run 脚本会覆盖 |
| `APPLE_TEAM_ID` | 真机必填 | 不需要 | Apple 开发者 Team ID |
| `IOS_DEVICE_UDID` | 可选 | — | 留空则自动选第一台 iOS 设备 |
| `ANDROID_DEVICE_UDID` | — | 可选 | `adb devices` 中的 serial，留空自动选 |
| `CASE_SCREENSHOTS` | 可选 | 可选 | `1` 开启用例前/后/失败自动截图（默认 `1`） |
| `CASE_RECORDING` | 可选 | — | `1` 开启 iOS 用例录屏 mp4（默认 `1`，需 ffmpeg） |
| `TEST_PHONE` | 登录必填 | 登录必填 | 手机号登录输入号码 |
| `TEST_PHONE_SMS` | 可选 | 可选 | SMS API 用完整号码（默认 `966-<TEST_PHONE>`） |
| `TEST_PASSWORD` | 登录必填 | 登录必填 | 密码登录路径 |

---

## 4. 运行用例

### 4.1 完整 E2E（YAML + Python，推荐）

```bash
# iOS（默认）
./scripts/run_e2e.sh
./scripts/run_e2e.sh -m smoke
./scripts/run_e2e.sh flows/home/

# Android
./scripts/run_e2e.sh --platform=android
./scripts/run_e2e.sh --platform=android -m smoke
./scripts/run_e2e.sh --platform=android flows/home/
```

### 4.2 指定设备

```bash
# iOS
./scripts/run_e2e.sh --device=00008110-000E059436EA201E

# Android
./scripts/run_e2e.sh --platform=android --device=4858513754573398
```

### 4.3 仅跑 YAML flows（不启 pytest）

```bash
# iOS
./scripts/run_on_device.sh --platform ios --tags smoke

# Android
./scripts/run_on_device.sh --platform android --tags smoke
./scripts/run_on_device.sh --platform android flows/debug/test_android_smoke.yaml
```

### 4.4 仅跑 Python pytest

```bash
./scripts/run_e2e.sh pye2e/tests/auth/test_xxx.py -v
./scripts/run_e2e.sh --platform=android pye2e/tests/recorded/test_xxx.py -v
```

### 4.5 iOS 与 Android 差异速查

| 能力 | iOS | Android |
|------|-----|---------|
| 主入口 | `./scripts/run_e2e.sh` | `./scripts/run_e2e.sh --platform=android` |
| Team ID | 真机必填 | 不需要 |
| 元素 ID | `accessibilityIdentifier` | `contentDescription` 或 `resource-id` |
| UI Server | 直连 WDA | maestro-runner `/source` |
| Apple 登录 case | 支持 | 自动 skip（`ios_only`） |

---

## 5. 用例截图与录屏报告

执行用例时可通过环境变量控制是否自动采集截图/录屏，并写入 `reports/cases/<用例名>/report.html`。

### 5.1 开关说明

| 变量 | 默认 | 作用 |
|------|------|------|
| `CASE_SCREENSHOTS` | `1` | 用例 `-before` / `-after` / `-error` 自动截图 |
| `CASE_RECORDING` | `1` | iOS 全程录屏 → `videos/<用例名>.mp4` |

### 5.2 操作步骤

```bash
cd sc-ios-auto-test

# 1. 跑用例（默认开启截图 + 录屏）
./scripts/run_e2e.sh flows/recorded/test_message_gift_panel_display.yaml
# 或
./sc run test_message_gift_panel_display

# 2. 关闭截图（快速冒烟）
CASE_SCREENSHOTS=0 ./scripts/run_e2e.sh -m smoke

# 3. 关闭录屏
CASE_RECORDING=0 ./sc run test_message_gift_panel_display

# 4. 打开报告（必须用 HTTP，录屏才可播放）
./scripts/open_report.sh test_message_gift_panel_display
# 或
./sc report test_message_gift_panel_display
```

### 5.3 报告里看什么

1. 浏览器打开 `http://localhost:8790/report.html`（由 `open_report.sh` 启动本地 HTTP）
2. 左侧选中用例 flow
3. 右侧 **「用例媒体」**：录屏播放器 + 截图缩略图（before / after / error）
4. 下方步骤时间线：各 `takeScreenshot` 步骤及失败步骤截图

### 5.4 手动补截图

**YAML：**

```yaml
- takeScreenshot: "01_before"
- tapOn:
    id: "gift_btn"
- takeScreenshot: "02_after"
```

**Python：**

```python
from lib.case_helpers import safe_screenshot
safe_screenshot(m, "gift_panel_open")
```

> 详细说明见 [case-media-guide.md](./case-media-guide.md)、[recording-ops.md](./recording-ops.md) §报告路径

---

## 6. 录制用例

iOS 与 Android 共用同一套录制控制台（http://localhost:3200），底层驱动不同。

### 6.1 启动录制

```bash
# iOS
./scripts/start_recording.sh

# Android（需先安装驱动，见 §2.3）
./scripts/start_recording.sh --platform android

# 指定设备
./scripts/start_recording.sh --device=<UDID 或 serial>

# 打开控制台
open http://localhost:3200
```

### 6.2 录制流程

1. 浏览器打开 http://localhost:3200，等待设备画面连接
2. 点击 **Start** 开始录制
3. 在左侧设备镜像上点击元素 → 自动生成 tap 步骤
4. 切换 Tap / Swipe / Input / Back 等模式
5. 右侧预览 YAML / Python 代码
6. 输入用例名，点击 **Save**：
   - YAML → `flows/recorded/<用例名>.yaml`
   - Python → `pye2e/tests/recorded/<用例名>.py`
7. 点击 **Run** 验证：
   - iOS → `./scripts/run_e2e.sh`
   - Android → `./scripts/run_e2e.sh --platform=android`

### 6.3 iOS 与 Android 录制差异

| 能力 | iOS | Android |
|------|-----|---------|
| 启动命令 | `./scripts/start_recording.sh` | `./scripts/start_recording.sh --platform android` |
| 屏幕镜像 | WDA MJPEG ~15fps | maestro `/screenshot` 轮询 ~8fps |
| 元素 ID | `accessibilityIdentifier` | `contentDescription` / `resource-id` |
| 操作延迟 | WDA 直连（低） | maestro HTTP（略高） |
| Team ID | 真机必填 | 不需要 |

### 6.4 元素 ID 对齐（跨平台复用）

建议在 Android 端为关键控件设置与 iOS 相同的 `contentDescription`：

| 示例 ID | 用途 |
|---------|------|
| `tab_home` | 首页 Tab |
| `tab_profile` | 个人 Tab |
| `login_page` | 登录页 |
| `home_page` | 首页 |
| `settings_button` | 设置按钮 |

这样录制的 YAML / Python 用例可不加平台 tag，双端通用。

---

## 7. 平台用例规范

### 7.1 标记规则

| 标记 | 含义 |
|------|------|
| **无标记** | 双平台通用（iOS + Android 都会跑） |
| `ios_only` | 仅 iOS（Android 自动 skip） |
| `android_only` | 仅 Android（iOS 自动 skip） |

### 7.2 YAML 用例

```yaml
appId: ${APP_ID}
tags:
  - smoke
  # - ios_only      # 取消注释则仅 iOS
  # - android_only  # 取消注释则仅 Android
---
- launchApp:
    appId: ${APP_ID}
```

### 7.3 Python 用例

```python
import pytest

@pytest.mark.ios_only
def test_apple_login(app):
    ...  # 仅 iOS 运行

# 无 marker = 双平台通用
def test_tab_navigation(app):
    ...
```

### 7.4 录制默认行为

录制生成的用例**默认不加平台 tag**（视为通用）。平台专用流程请手动加 `ios_only` / `android_only`。

> 详细说明见 [platform-cases.md](./platform-cases.md)

---

## 8. 冒烟验证

连接设备后，可用最小 flow 验证环境是否正常：

```bash
# Android 最小冒烟（仅 launchApp）
./scripts/run_on_device.sh --platform android flows/debug/test_android_smoke.yaml

# iOS / 跨平台 splash 用例（需元素 ID 已对齐）
./scripts/run_on_device.sh --platform ios flows/home/test_splash_screen.yaml
./scripts/run_on_device.sh --platform android flows/home/test_splash_screen.yaml
```

预期：`test_android_smoke.yaml` 在驱动安装正确、App 已安装时应 **PASSED**。

---

## 9. 故障排查

### 9.1 通用

| 现象 | 处理 |
|------|------|
| 浏览器 `localhost:3200` 拒绝连接 | 先执行 `./scripts/start_recording.sh`（或 Android 加 `--platform android`） |
| 录制页无设备画面 | 确认 maestro serve（:9900）运行中；强制刷新 `Cmd+Shift+R` |
| 页面识别为 unknown | 检查控件是否设置了 accessibility ID / contentDescription |
| 报告里无录屏/截图 | 用 `./scripts/open_report.sh` 打开；确认 `CASE_SCREENSHOTS`/`CASE_RECORDING=1`；iOS 录屏需 ffmpeg + MJPEG :9100 |

### 9.2 iOS

| 现象 | 处理 |
|------|------|
| `./scripts/run_e2e.sh` 超时 | 确认 iPhone USB 连接 + 信任此电脑；检查 `.env` 中 `IOS_DEVICE_UDID`、`APPLE_TEAM_ID` |
| WDA 启动失败 | 查看 `logs/maestro-serve.log`；确认 `MAESTRO_WDA_BUNDLE_ID` 配置 |

### 9.3 Android

| 现象 | 处理 |
|------|------|
| `adb devices` 为空 | 检查 USB 调试 / 模拟器是否启动；`adb kill-server && adb start-server` |
| maestro-runner serve 启动失败 | 确认设备上已安装被测 App；重新运行 `./scripts/install_android_drivers.sh` |
| `unknown command` / drivers 目录不存在 | 执行 `./scripts/install_android_drivers.sh` 下载 UIAutomator2 APK |
| 断言失败（找不到元素） | 确认 Android 控件 `contentDescription` 与 iOS ID 对齐 |
| 镜像帧率低 | Android 使用截图轮询 ~8fps，属正常现象，不影响录制准确性 |

> Android 专项说明见 [android-setup.md](./android-setup.md)

---

## 10. 相关文档

| 文档 | 内容 |
|------|------|
| [e2e-operations.md](./e2e-operations.md) | 本文：统一操作步骤 |
| [recording-ops.md](./recording-ops.md) | 录制 / `./sc` 快捷命令与报告 |
| [case-media-guide.md](./case-media-guide.md) | 用例截图与录屏报告 |
| `.cursor/skills/e2e-case-media/SKILL.md` | 截图/录屏 Agent Skill |
| `.cursor/skills/e2e-recorder-ops/SKILL.md` | `./sc` 日常操作 Skill |
| `.cursor/skills/e2e-case-authoring/SKILL.md` | 用例编写 Skill |
| [android-setup.md](./android-setup.md) | Android 接入细节与元素规范 |
| [platform-cases.md](./platform-cases.md) | 跨平台用例标记与过滤 |
| [AGENTS.md](../AGENTS.md) | 项目入口与 AI 开发指引 |
| `.cursor/skills/e2e-test-dev/SKILL.md` | 编写/调试/运行 case 完整指南 |
| `.cursor/skills/e2e-test-dev/case-recorder.md` | 录制控制台 API 与架构 |

---

## 附录：常用命令速查

```bash
# ── 环境 ──
./scripts/install_android_drivers.sh    # Android 首次驱动安装
adb devices                               # 查看 Android 设备
./bin/maestro-runner --version            # 验证 maestro-runner

# ── 运行 ──
./scripts/run_e2e.sh -m smoke                                    # iOS smoke
./scripts/run_e2e.sh --platform=android -m smoke                   # Android smoke
./scripts/run_on_device.sh --platform android flows/debug/test_android_smoke.yaml

# ── 录制 ──
./scripts/start_recording.sh                                     # iOS 录制
./scripts/start_recording.sh --platform android                    # Android 录制
open http://localhost:3200                                       # 打开控制台

# ── 报告（截图 / 录屏）──
CASE_SCREENSHOTS=1 ./sc run test_message_gift_panel_display
CASE_RECORDING=0 ./sc run test_message_gift_panel_display
./sc report test_message_gift_panel_display
./scripts/open_report.sh test_message_gift_panel_display

# ── 停止服务 ──
for p in 9900 3200; do lsof -tiTCP:$p -sTCP:LISTEN | xargs kill -9 2>/dev/null; done
```
