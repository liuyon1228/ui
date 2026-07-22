#!/bin/bash
# 确保 Android 驱动 APK 存在（由 run_e2e / start_recording 调用）
ensure_android_drivers() {
    local project_dir="${1:-}"
    local drivers_dir="$project_dir/drivers/android"
    local marker="$drivers_dir/appium-uiautomator2-server-v9.11.1.apk"
    if [ ! -f "$marker" ]; then
        echo "⚠️  Android drivers missing, installing..."
        bash "$project_dir/scripts/install_android_drivers.sh"
    fi
}
