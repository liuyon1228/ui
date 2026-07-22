# 跨平台用例与平台过滤

> **操作步骤总览**见 [e2e-operations.md](./e2e-operations.md)。本文聚焦平台标记规则。

## 原则

- **无平台标记** → 双平台通用（iOS / Android 都会跑）
- **`ios_only`** → 仅 iOS（Android 自动 skip）
- **`android_only`** → 仅 Android（iOS 自动 skip）

通用用例通过 `${APP_ID}` / `platform_config.APP_ID` 自动切换包名，元素 ID 需在两端对齐（iOS `accessibilityIdentifier` ↔ Android `contentDescription`）。

## 运行命令

> 完整命令见 [e2e-operations.md §4](./e2e-operations.md#4-运行用例)。

```bash
# iOS（默认）
./scripts/run_e2e.sh -m smoke

# Android
./scripts/run_e2e.sh --platform=android -m smoke

# 单条 YAML
./scripts/run_on_device.sh --platform android flows/debug/test_android_smoke.yaml
```

## YAML 用例

```yaml
appId: ${APP_ID}
tags:
  - smoke
  # - ios_only      # 仅 iOS
  # - android_only  # 仅 Android
---
- launchApp:
    appId: ${APP_ID}
```

## Python 用例

```python
import pytest

@pytest.mark.ios_only
def test_apple_login(app):
    ...

# 无 marker = 双平台通用
def test_tab_navigation(app):
    ...
```

## 录制

```bash
# iOS
./scripts/start_recording.sh

# Android（需先安装驱动，脚本会自动检测）
./scripts/start_recording.sh --platform android
```

录制生成的用例**默认不加平台 tag**（视为通用）。平台专用流程请手动加 `ios_only` / `android_only`。

## Android 驱动（首次必做）

```bash
./scripts/install_android_drivers.sh
```

`run_e2e.sh --platform=android` 和 `start_recording.sh --platform android` 会自动调用。
