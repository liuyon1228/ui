# Android E2E 接入指南

> **操作步骤总览**见 [e2e-operations.md](./e2e-operations.md)。本文聚焦 Android 专项配置与细节。

本文说明如何在现有 maestro-runner + pytest 框架上运行 Android 测试。

## 前置条件

| 依赖 | 用途 |
|------|------|
| Java 17+ | maestro-runner 运行时 |
| Android SDK + adb | 设备连接 |
| Python 3.10+ | pytest / UI Server |
| 已安装 SoulChill Android App | 被测应用（包名 `com.live.soulchill`） |

```bash
# 1. 安装 Android 驱动（首次必做，约 19MB）
./scripts/install_android_drivers.sh

# 2. 验证设备
adb devices

# 3. 验证 maestro-runner
./bin/maestro-runner --version
```

## 配置 .env

```bash
MAESTRO_PLATFORM=android          # 可选，run 脚本会覆盖
APP_ID_ANDROID=com.live.soulchill
ANDROID_DEVICE_UDID=              # adb devices 中的 serial，留空则自动选第一台
```

## 运行方式

> 完整命令见 [e2e-operations.md §4](./e2e-operations.md#4-运行用例)。

### 1. 完整 E2E（推荐，YAML + Python）

```bash
./scripts/run_e2e.sh --platform=android
./scripts/run_e2e.sh --platform=android -m smoke
./scripts/run_e2e.sh --platform=android flows/home/
```

### 2. 仅 YAML flows（不启 pytest）

```bash
./scripts/run_on_device.sh --platform android --tags smoke
```

### 3. 指定设备

```bash
./scripts/run_e2e.sh --platform=android --device=emulator-5554
```

## 与 iOS 的差异

| 能力 | iOS | Android |
|------|-----|---------|
| 主入口 | `./scripts/run_e2e.sh` | `./scripts/run_e2e.sh --platform=android` |
| Team ID | 必填 | 不需要 |
| 元素 ID | `accessibilityIdentifier` → WDA `name` | `contentDescription` 或 `resource-id` |
| UI Server | 直连 WDA | 通过 maestro-runner `/source` |
| Case 录制 | `./scripts/start_recording.sh` | `./scripts/start_recording.sh --platform android` |
| Apple 登录 case | 支持 | 自动 skip |

## Android 元素定位规范

maestro-runner 的 `tap(id=xxx)` 在 Android 上匹配 **contentDescription** 或 **resource-id**（CONTAINS 匹配，与 iOS 相同）。

建议在 Android 端为关键控件设置与 iOS 相同的 `contentDescription`，例如：

- `tab_home`、`tab_profile`、`login_page`
- `settings_button`、`home_page`

这样现有 YAML / Python case 可跨平台复用。

## 冒烟验证

```bash
# 连接设备后跑一条静态 flow
./scripts/run_on_device.sh --platform android flows/home/test_splash_screen.yaml
```

## 故障排查

**adb devices 为空**
- 检查 USB 调试 / 模拟器是否启动
- `adb kill-server && adb start-server`

**maestro-runner serve 启动失败**
- 确认设备上已安装被测 App
- 首次运行会自动安装 UIAutomator2 driver，需网络

**页面识别为 unknown**
- 确认 Android 控件已设置 `contentDescription`（与 iOS accessibility ID 对齐）
- 检查 `MAESTRO_PLATFORM=android` 是否传入 UI Server

## Case 录制（Android）

完整录制流程见 [e2e-operations.md §5](./e2e-operations.md#5-录制用例)。

```bash
adb devices
./scripts/start_recording.sh --platform android
open http://localhost:3200
```

**Android 录制注意：**

- App 关键控件需设置 `contentDescription`（与 iOS ID 命名一致，如 `tab_home`）
- 首次启动会自动安装 UIAutomator2 driver，需网络
- 镜像帧率 ~8fps，低于 iOS 属正常现象，不影响步骤录制准确性
