#!/usr/bin/env bash
# E2E 测试 — 外部 WDA + serve_bridge + pytest（不启动 maestro-runner WDA）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PYE2E_DIR="$PROJECT_DIR/pye2e"
export PATH="$PROJECT_DIR/bin:$PATH"
export EXTERNAL_WDA=1

REPORT_DIR="$PROJECT_DIR/reports"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
mkdir -p "$REPORT_DIR"

if [ -f "$PROJECT_DIR/.env" ]; then
  eval "$(grep -E '^(WDA_PORT|WDA_HOST|UI_SERVER_PORT|APPLE_TEAM_ID)=' "$PROJECT_DIR/.env" 2>/dev/null || true)"
fi
export WDA_PORT="${WDA_PORT:-8100}"
UI_PORT="${UI_SERVER_PORT:-3100}"
SERVE_PORT=9900
PYTEST_ARGS=("$@")

echo "🚀 sc-ui-e2e Runner (external WDA + serve_bridge)"
echo "   WDA port:   $WDA_PORT"
echo "   Serve port: $SERVE_PORT"
echo ""

"$PROJECT_DIR/scripts/check_wda.sh"

# UI Server
echo "🚀 Starting UI Server on port $UI_PORT..."
cd "$PROJECT_DIR/server" && WDA_PORT="$WDA_PORT" UI_SERVER_PORT="$UI_PORT" \
  python -m uvicorn app.main:app --host 0.0.0.0 --port "$UI_PORT" --log-level info &
UI_SERVER_PID=$!
cd "$PROJECT_DIR"

# serve_bridge（若未运行则启动）
if ! curl -sf "http://localhost:$SERVE_PORT/health" >/dev/null 2>&1; then
  echo "🚀 Starting serve_bridge on port $SERVE_PORT..."
  python -m serve_bridge --port "$SERVE_PORT" --output "$REPORT_DIR/$TIMESTAMP" &
  SERVE_PID=$!
  STARTED_SERVE=1
else
  echo "✓ serve_bridge already running"
  SERVE_PID=""
  STARTED_SERVE=0
fi

cleanup() {
  echo ""
  if [ "${STARTED_SERVE:-0}" -eq 1 ] && [ -n "${SERVE_PID:-}" ] && kill -0 "$SERVE_PID" 2>/dev/null; then
    echo "🛑 Stopping serve_bridge (PID $SERVE_PID)..."
    kill "$SERVE_PID" 2>/dev/null || true
  fi
  if kill -0 "$UI_SERVER_PID" 2>/dev/null; then
    echo "🛑 Stopping UI Server (PID $UI_SERVER_PID)..."
    kill "$UI_SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

echo "⏳ Waiting for services..."
for i in {1..30}; do
  if curl -sf "http://localhost:$UI_PORT/health" >/dev/null 2>&1 \
     && curl -sf "http://localhost:$SERVE_PORT/health" >/dev/null 2>&1; then
    echo "✅ Services ready"
    break
  fi
  sleep 1
done

SERVE_REPORT_DIR="$REPORT_DIR/$TIMESTAMP"
mkdir -p "$SERVE_REPORT_DIR"

echo "🧪 Running pytest..."
cd "$PROJECT_DIR"
MAESTRO_SERVE_URL="http://localhost:$SERVE_PORT" \
MAESTRO_REPORT_DIR="$SERVE_REPORT_DIR" \
WDA_PORT="$WDA_PORT" \
PYTHONPATH="$PYE2E_DIR" \
python -m pytest "${PYTEST_ARGS[@]}"

echo "📊 Report: $SERVE_REPORT_DIR"
