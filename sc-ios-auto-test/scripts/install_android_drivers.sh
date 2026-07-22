#!/usr/bin/env bash
# 下载 maestro-runner Android UIAutomator2 驱动 APK（首次 Android 测试/录制前执行）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DRIVERS_DIR="$(dirname "$SCRIPT_DIR")/drivers/android"
BASE_URL="https://raw.githubusercontent.com/devicelab-dev/maestro-runner/main/drivers/android"

APKS=(
  appium-uiautomator2-server-v9.11.1.apk
  appium-uiautomator2-server-debug-androidTest.apk
  devicelab-android-driver.apk
  devicelab-android-driver-test.apk
)

mkdir -p "$DRIVERS_DIR"
missing=0
for apk in "${APKS[@]}"; do
  if [ ! -f "$DRIVERS_DIR/$apk" ]; then
    missing=1
    echo "⬇️  Downloading $apk ..."
    curl -fsSL "$BASE_URL/$apk" -o "$DRIVERS_DIR/$apk"
  fi
done

if [ "$missing" -eq 0 ]; then
  echo "✅ Android drivers already present: $DRIVERS_DIR"
else
  echo "✅ Android drivers installed: $DRIVERS_DIR"
fi
