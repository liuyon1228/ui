#!/usr/bin/env bash
# 录制环境保活守护 — 在 Terminal.app 中运行，自动重启断开的 maestro/recorder
#
# 用法:
#   ./scripts/keep_alive.sh          # 前台守护（推荐）
#   ./scripts/keep_alive.sh --bg     # 后台守护
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"
export PATH="$PROJECT_DIR/.local/bin:$PROJECT_DIR/bin:$HOME/.maestro/bin:$PATH"

if [ -f ".env" ]; then
  eval "$(grep -E '^(APPLE_TEAM_ID|MAESTRO_WDA_BUNDLE_ID|WDA_PORT)=' .env 2>/dev/null || true)"
fi
export MAESTRO_WDA_BUNDLE_ID="${MAESTRO_WDA_BUNDLE_ID:-dev.yongliu.WebDriverAgentRunner}"
TEAM_ID="${APPLE_TEAM_ID:-G2CZHBTNV9}"
WDA_PORT="${WDA_PORT:-8386}"

FAIL_STREAK=0
FAIL_THRESHOLD=3
CHECK_INTERVAL=15
RESTART_COOLDOWN=90
LAST_RESTART=0

is_healthy() {
  curl -sf http://localhost:9900/health >/dev/null 2>&1 \
    && curl -sf "http://localhost:${WDA_PORT}/status" >/dev/null 2>&1 \
    && curl -sf http://localhost:3200/api/device >/dev/null 2>&1
}

start_all() {
  echo "[$(date '+%H:%M:%S')] 启动录制环境..."
  for port in 9900 8386 9100 3200; do
    lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null || true
  done
  pkill -f "maestro-runner.*serve" 2>/dev/null || true
  pkill -f "recorder.app" 2>/dev/null || true
  sleep 3

  nohup maestro-runner --platform ios --team-id "$TEAM_ID" serve --port 9900 \
    --output reports/recorder_session >> logs/maestro-serve.log 2>&1 &
  echo $! > logs/maestro-serve.pid

  for i in $(seq 1 90); do
    curl -sf http://localhost:9900/health >/dev/null 2>&1 \
      && curl -sf "http://localhost:${WDA_PORT}/status" >/dev/null 2>&1 && break
    sleep 3
  done
  sleep 3

  nohup python -m recorder.app --port 3200 --maestro-url http://localhost:9900 \
    >> logs/recorder.log 2>&1 &
  echo $! > logs/recorder.pid

  for i in $(seq 1 30); do
    curl -sf http://localhost:3200/api/device >/dev/null 2>&1 && break
    sleep 3
  done
  echo "[$(date '+%H:%M:%S')] ✅ 环境就绪 http://localhost:3200"
  LAST_RESTART=$(date +%s)
}

watch_loop() {
  while true; do
    if is_healthy; then
      FAIL_STREAK=0
      sleep "$CHECK_INTERVAL"
      continue
    fi
    FAIL_STREAK=$((FAIL_STREAK + 1))
    echo "[$(date '+%H:%M:%S')] ⚠️ 健康检查失败 (${FAIL_STREAK}/${FAIL_THRESHOLD})"
    if [ "$FAIL_STREAK" -lt "$FAIL_THRESHOLD" ]; then
      sleep "$CHECK_INTERVAL"
      continue
    fi
    NOW=$(date +%s)
    if [ $((NOW - LAST_RESTART)) -lt "$RESTART_COOLDOWN" ]; then
      echo "[$(date '+%H:%M:%S')] 跳过重启（冷却中）"
      sleep "$CHECK_INTERVAL"
      continue
    fi
    echo "[$(date '+%H:%M:%S')] ⚠️ 连接断开，正在重启..."
    FAIL_STREAK=0
    start_all
    sleep 5
  done
}

if [ "${1:-}" = "--bg" ]; then
  nohup bash "$0" >> logs/keep-alive.log 2>&1 &
  echo "保活守护已后台启动 PID=$!，日志: logs/keep-alive.log"
  exit 0
fi

echo "=== 录制环境保活守护 ==="
echo "按 Ctrl+C 停止"
start_all
watch_loop
