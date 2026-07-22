#!/bin/bash
# Shared platform env resolution for E2E scripts.
# Usage: source scripts/_platform_env.sh && load_project_env "$PROJECT_DIR" && setup_platform_env ios "$PROJECT_DIR"

load_project_env() {
    local project_dir="${1:-}"

    if [ -z "$project_dir" ]; then
        return 0
    fi

    if [ -f "$project_dir/.env" ]; then
        # shellcheck disable=SC1090
        set -a
        source <(
            grep -E '^(APP_ID_IOS|APP_ID_ANDROID|MAESTRO_PLATFORM|ANDROID_DEVICE_UDID|IOS_DEVICE_UDID|APPLE_TEAM_ID|MAESTRO_WDA_BUNDLE_ID|UI_SERVER_PORT|TEST_PHONE|TEST_PHONE_SMS|TEST_PASSWORD)=' \
                "$project_dir/.env" 2>/dev/null || true
        )
        set +a
    fi
}

setup_platform_env() {
    local platform="${1:-ios}"
    local project_dir="${2:-}"

    export MAESTRO_PLATFORM="$platform"

    if [ "$platform" = "android" ]; then
        export APP_ID="${APP_ID_ANDROID:-com.live.soulchill}"
    else
        export APP_ID="${APP_ID_IOS:-live.soulchill.ios}"
    fi
}

resolve_device_udid() {
    local platform="${1:-ios}"

    if [ "$platform" = "android" ]; then
        echo "${ANDROID_DEVICE_UDID:-}"
    else
        echo "${IOS_DEVICE_UDID:-}"
    fi
}

terminate_pid() {
    local pid="${1:-}"
    local label="${2:-process}"

    if [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; then
        return 0
    fi

    echo "🛑 Stopping $label (PID $pid)..."
    kill "$pid" 2>/dev/null || true
    for _ in {1..10}; do
        if ! kill -0 "$pid" 2>/dev/null; then
            return 0
        fi
        sleep 0.5
    done
    echo "⚠️  $label did not exit after TERM, forcing kill..."
    kill -9 "$pid" 2>/dev/null || true
}
