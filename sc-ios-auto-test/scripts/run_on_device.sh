#!/bin/bash
# ============================================================
# 通用真机测试脚本 - 支持 iOS 和 Android
# 用法:
#   ./scripts/run_on_device.sh --platform ios [--team-id TEAM_ID] [--tags smoke]
#   ./scripts/run_on_device.sh --platform android [--tags smoke]
#   ./scripts/run_on_device.sh --platform android flows/debug/test_android_smoke.yaml
# ============================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

export PATH="$PROJECT_DIR/bin:$HOME/.maestro/bin:$PATH"

# shellcheck source=_platform_env.sh
source "$SCRIPT_DIR/_platform_env.sh"
load_project_env "$PROJECT_DIR"

REPORT_DIR="$PROJECT_DIR/reports"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
PLATFORM="ios"
TAGS=""
TEAM_ID="${APPLE_TEAM_ID:-}"
DEVICE_UDID=""
TARGET_PATH=""
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
    case $1 in
        --platform) PLATFORM="$2"; shift 2 ;;
        --team-id) TEAM_ID="$2"; shift 2 ;;
        --device) DEVICE_UDID="$2"; shift 2 ;;
        --tags) TAGS="$2"; shift 2 ;;
        *.yaml|*.yml|flows/*|pye2e/*)
            TARGET_PATH="$1"; shift ;;
        *) EXTRA_ARGS="$EXTRA_ARGS $1"; shift ;;
    esac
done

setup_platform_env "$PLATFORM" "$PROJECT_DIR"

if [ "$PLATFORM" = "android" ]; then
    # shellcheck source=_ensure_android_drivers.sh
    source "$SCRIPT_DIR/_ensure_android_drivers.sh"
    ensure_android_drivers "$PROJECT_DIR"
fi

if [ "$PLATFORM" = "ios" ]; then
    if [ -z "$TEAM_ID" ]; then
        echo "❌ Error: iOS requires APPLE_TEAM_ID. Use --team-id=XXX or set in .env"
        exit 1
    fi
fi

if [ -z "$DEVICE_UDID" ]; then
    DEVICE_UDID="$(resolve_device_udid "$PLATFORM")"
fi

if [ -z "$TARGET_PATH" ]; then
    TARGET_PATH="$PROJECT_DIR/flows/"
fi

mkdir -p "$REPORT_DIR"
OUT_DIR="$REPORT_DIR/${PLATFORM}_${TAGS:-all}_$TIMESTAMP"
mkdir -p "$OUT_DIR"

SERVE_ARGS=(maestro-runner --platform "$PLATFORM")
if [ -n "$DEVICE_UDID" ]; then
    SERVE_ARGS+=(--device "$DEVICE_UDID")
fi
if [ "$PLATFORM" = "ios" ]; then
    SERVE_ARGS+=(--team-id "$TEAM_ID")
fi
SERVE_ARGS+=(test)
SERVE_ARGS+=(
    -e "APP_ID=$APP_ID"
    -e "MAESTRO_PLATFORM=$PLATFORM"
    --output "$OUT_DIR"
    --flatten
)
[ -n "$TAGS" ] && SERVE_ARGS+=(--include-tags "$TAGS")
SERVE_ARGS+=(${EXTRA_ARGS:+$EXTRA_ARGS} "$TARGET_PATH")

echo "📱 Running tests on $PLATFORM device..."
echo "   Platform:  $PLATFORM"
echo "   App ID:    $APP_ID"
echo "   Target:    $TARGET_PATH"
[ "$PLATFORM" = "ios" ] && echo "   Team ID:   $TEAM_ID"
[ -n "$DEVICE_UDID" ] && echo "   Device:    $DEVICE_UDID"
echo "   Tags:      ${TAGS:-all}"
echo "   Report:    $OUT_DIR"
echo ""

"${SERVE_ARGS[@]}"

echo ""
echo "✅ Tests completed. Report: $OUT_DIR/report.html"
