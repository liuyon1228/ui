#!/bin/bash
# ============================================================
# 通用真机测试脚本 - 支持 iOS 和 Android
# 用法:
#   ./scripts/run_on_device.sh --platform ios [--team-id TEAM_ID] [--tags smoke]
#   ./scripts/run_on_device.sh --platform android [--tags dynamic]
# 如不传 --team-id，iOS 测试自动从 .env 读取 APPLE_TEAM_ID
# ============================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

export PATH="$PROJECT_DIR/bin:$HOME/.maestro/bin:$PATH"

# 从 .env 读取默认配置
if [ -f "$PROJECT_DIR/.env" ]; then
    eval "$(grep -E '^APPLE_TEAM_ID=' "$PROJECT_DIR/.env")"
fi

REPORT_DIR="$PROJECT_DIR/reports"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
PLATFORM="ios"
TAGS=""
TEAM_ID="${APPLE_TEAM_ID:-}"
EXTRA_ARGS=""

while [[ $# -gt 0 ]]; do
    case $1 in
        --platform) PLATFORM="$2"; shift 2 ;;
        --team-id) TEAM_ID="$2"; shift 2 ;;
        --tags) TAGS="$2"; shift 2 ;;
        *) EXTRA_ARGS="$EXTRA_ARGS $1"; shift ;;
    esac
done

mkdir -p "$REPORT_DIR"

CMD="maestro-runner --platform $PLATFORM"
if [ "$PLATFORM" = "ios" ]; then
    if [ -z "$TEAM_ID" ]; then
        echo "❌ Error: iOS requires APPLE_TEAM_ID. Use --team-id=XXX or set in .env"
        exit 1
    fi
    CMD="$CMD --team-id $TEAM_ID"
fi
CMD="$CMD test --env $PROJECT_DIR/.env"
[ -n "$TAGS" ] && CMD="$CMD --include-tags $TAGS"
CMD="$CMD --format junit --output $REPORT_DIR/${PLATFORM}_${TAGS:-all}_$TIMESTAMP.xml"
CMD="$CMD $EXTRA_ARGS $PROJECT_DIR/flows/"

echo "📱 Running tests on $PLATFORM device..."
echo "   Platform:  $PLATFORM"
[ "$PLATFORM" = "ios" ] && echo "   Team ID:   $TEAM_ID"
echo "   Tags:      ${TAGS:-all}"
echo "   Timestamp: $TIMESTAMP"
echo ""

eval $CMD

echo ""
echo "✅ Tests completed. Report: $REPORT_DIR/${PLATFORM}_${TAGS:-all}_$TIMESTAMP.xml"
