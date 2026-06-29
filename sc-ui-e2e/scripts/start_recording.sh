#!/usr/bin/env bash
# 一键启动：外部 WDA + serve_bridge + Case Recorder
# WDA 需先在 Xcode 中启动，并运行 ./scripts/start_iproxy.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

mkdir -p .local/bin logs
ln -sf "$(command -v python3)" .local/bin/python 2>/dev/null || true
export PATH="$PROJECT_DIR/.local/bin:$PROJECT_DIR/bin:$PATH"
export EXTERNAL_WDA=1
export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="${PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK:-True}"

if [ -f ".env" ]; then
  eval "$(grep -E '^(WDA_HOST|WDA_PORT|UI_SERVER_PORT)=' .env 2>/dev/null || true)"
fi
export WDA_PORT="${WDA_PORT:-8100}"

echo "=== sc-ui-e2e 录制环境（外部 WDA）==="
echo "WDA Port    : $WDA_PORT"
echo ""

./scripts/check_wda.sh

echo "🧹 清理旧 serve/recorder 进程..."
for port in 9900 3200; do
  lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null || true
done
pkill -f "serve_bridge" 2>/dev/null || true
pkill -f "recorder.app" 2>/dev/null || true
sleep 1

echo "🚀 启动 serve_bridge (9900)..."
nohup python -m serve_bridge --port 9900 --output reports/recorder_session \
  > logs/serve-bridge.log 2>&1 &
echo $! > logs/serve-bridge.pid
disown

echo "⏳ 等待 serve_bridge..."
for i in $(seq 1 30); do
  if curl -sf http://localhost:9900/health >/dev/null 2>&1; then
    echo "✅ serve_bridge 就绪"
    break
  fi
  if [ "$i" -eq 30 ]; then
    echo "❌ serve_bridge 超时，查看 logs/serve-bridge.log"
    exit 1
  fi
  sleep 2
done

echo "🚀 启动 Recorder (3200)..."
nohup python -m recorder.app --port 3200 --maestro-url http://localhost:9900 \
  > logs/recorder.log 2>&1 &
echo $! > logs/recorder.pid
disown

for i in $(seq 1 30); do
  if curl -sf http://localhost:3200/api/device >/dev/null 2>&1; then
    echo "✅ Recorder 就绪: http://localhost:3200"
    break
  fi
  if [ "$i" -eq 30 ]; then
    echo "❌ Recorder 超时"
    exit 1
  fi
  sleep 2
done

open http://localhost:3200 2>/dev/null || true
echo ""
echo "停止: for p in 9900 3200; do lsof -tiTCP:\$p -sTCP:LISTEN | xargs kill -9; done"
