#!/bin/bash
# ============================================================
# 冒烟测试 - iOS 真机 (通过 maestro-runner)
# 用法: ./scripts/run_smoke_real_device.sh [--team-id TEAM_ID]
# 如不传 --team-id，自动从 .env 读取 APPLE_TEAM_ID
# ============================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

export PATH="$PROJECT_DIR/bin:$HOME/.maestro/bin:$PATH"

REPORT_DIR="$PROJECT_DIR/reports"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

mkdir -p "$REPORT_DIR"

# 从 .env 读取默认 Team ID
if [ -f "$PROJECT_DIR/.env" ]; then
    eval "$(grep -E '^APPLE_TEAM_ID=' "$PROJECT_DIR/.env")"
fi
TEAM_ID="${APPLE_TEAM_ID:-}"

for arg in "$@"; do
    case $arg in
        --team-id=*) TEAM_ID="${arg#*=}" ;;
    esac
done

if [ -z "$TEAM_ID" ]; then
    echo "❌ Error: APPLE_TEAM_ID not set. Use --team-id=XXX or set in .env"
    exit 1
fi

echo "📱 Running smoke tests on iOS real device..."
echo "   Team ID:   $TEAM_ID"
echo "   Timestamp: $TIMESTAMP"
echo ""

# ── 启动 UI 解析 Server ──────────────────────────────────────
if [ -f "$PROJECT_DIR/.env" ]; then
    eval "$(grep -E '^UI_SERVER_PORT=' "$PROJECT_DIR/.env")"
fi
UI_PORT="${UI_SERVER_PORT:-3100}"

echo "🚀 Starting UI Server on port $UI_PORT..."
cd "$PROJECT_DIR/server" && UI_SERVER_PORT="$UI_PORT" python -m uvicorn app.main:app --host 0.0.0.0 --port "$UI_PORT" --log-level info &
UI_SERVER_PID=$!
cd "$PROJECT_DIR"

cleanup() {
    if kill -0 "$UI_SERVER_PID" 2>/dev/null; then
        echo "🛑 Stopping UI Server (PID $UI_SERVER_PID)..."
        kill "$UI_SERVER_PID" 2>/dev/null
        wait "$UI_SERVER_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT

for i in {1..10}; do
    if curl -s "http://localhost:$UI_PORT/health" > /dev/null 2>&1; then
        echo "✅ UI Server is ready."
        break
    fi
    sleep 0.5
done

# ── 运行测试 ──────────────────────────────────────────────────
maestro-runner \
  --platform ios \
  --team-id "$TEAM_ID" \
  test \
  --env "$PROJECT_DIR/.env" \
  --include-tags smoke \
  --format junit \
  --output "$REPORT_DIR/smoke_real_device_$TIMESTAMP.xml" \
  "$PROJECT_DIR/flows/"

echo ""
echo "✅ Smoke tests on real device completed."
