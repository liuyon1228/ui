#!/bin/bash
# ============================================================
# Python E2E 测试 (pye2e) - 自动管理 maestro-runner serve 生命周期
# 用法:
#   ./scripts/run_pye2e.sh                          # 跑所有 case
#   ./scripts/run_pye2e.sh tests/auth/              # 只跑 auth 模块
#   ./scripts/run_pye2e.sh -m smoke                 # 按 marker 过滤
#   ./scripts/run_pye2e.sh --team-id=XXX            # 指定 Team ID
#   ./scripts/run_pye2e.sh --team-id=XXX -m auth    # 组合使用
# ============================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PYE2E_DIR="$PROJECT_DIR/pye2e"

export PATH="$PROJECT_DIR/bin:$HOME/.maestro/bin:$PATH"

REPORT_DIR="$PROJECT_DIR/reports"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

mkdir -p "$REPORT_DIR"

# ── 解析参数 ──────────────────────────────────────────────────
if [ -f "$PROJECT_DIR/.env" ]; then
    eval "$(grep -E '^APPLE_TEAM_ID=' "$PROJECT_DIR/.env")"
fi
TEAM_ID="${APPLE_TEAM_ID:-}"
SERVE_PORT=9900
PYTEST_ARGS=()

while [[ $# -gt 0 ]]; do
    case $1 in
        --team-id=*) TEAM_ID="${1#*=}"; shift ;;
        --team-id) TEAM_ID="$2"; shift 2 ;;
        --port=*) SERVE_PORT="${1#*=}"; shift ;;
        *) PYTEST_ARGS+=("$1"); shift ;;
    esac
done

if [ -z "$TEAM_ID" ]; then
    echo "❌ Error: APPLE_TEAM_ID not set. Use --team-id=XXX or set in .env"
    exit 1
fi

echo "🐍 Running Python E2E tests (pye2e)..."
echo "   Team ID:    $TEAM_ID"
echo "   Serve port: $SERVE_PORT"
echo "   Timestamp:  $TIMESTAMP"
echo "   pytest args: ${PYTEST_ARGS[*]:-<all>}"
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

# ── 启动 maestro-runner serve ────────────────────────────────
echo "🚀 Starting maestro-runner serve on port $SERVE_PORT..."
maestro-runner --platform ios --team-id "$TEAM_ID" serve --port "$SERVE_PORT" &
SERVE_PID=$!

cleanup() {
    echo ""
    if kill -0 "$SERVE_PID" 2>/dev/null; then
        echo "🛑 Stopping maestro-runner serve (PID $SERVE_PID)..."
        kill "$SERVE_PID" 2>/dev/null
        wait "$SERVE_PID" 2>/dev/null || true
    fi
    if kill -0 "$UI_SERVER_PID" 2>/dev/null; then
        echo "🛑 Stopping UI Server (PID $UI_SERVER_PID)..."
        kill "$UI_SERVER_PID" 2>/dev/null
        wait "$UI_SERVER_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT

# ── 等待服务就绪 ──────────────────────────────────────────────
echo "⏳ Waiting for UI Server..."
for i in {1..10}; do
    if curl -s "http://localhost:$UI_PORT/health" > /dev/null 2>&1; then
        echo "✅ UI Server is ready."
        break
    fi
    sleep 0.5
done

echo "⏳ Waiting for maestro-runner serve..."
for i in {1..30}; do
    if curl -s "http://localhost:$SERVE_PORT/health" > /dev/null 2>&1; then
        echo "✅ maestro-runner serve is ready."
        break
    fi
    if ! kill -0 "$SERVE_PID" 2>/dev/null; then
        echo "❌ maestro-runner serve exited unexpectedly."
        exit 1
    fi
    sleep 1
done

# ── 运行 pytest ──────────────────────────────────────────────
echo ""
echo "🧪 Running pytest..."
echo ""

cd "$PYE2E_DIR"
python -m pytest \
    --tb=short \
    --junitxml="$REPORT_DIR/pye2e_$TIMESTAMP.xml" \
    -v \
    "${PYTEST_ARGS[@]}"
EXIT_CODE=$?

echo ""
if [ $EXIT_CODE -eq 0 ]; then
    echo "✅ Python E2E tests passed. Report: $REPORT_DIR/pye2e_$TIMESTAMP.xml"
else
    echo "❌ Python E2E tests failed (exit code: $EXIT_CODE). Report: $REPORT_DIR/pye2e_$TIMESTAMP.xml"
fi

exit $EXIT_CODE
