#!/usr/bin/env bash
# 只启动 maestro-runner serve + WDA（跑用例用，不启录制页 3200）
#
# 用法:
#   ./scripts/start_serve.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

export PATH="$PROJECT_DIR/bin:$HOME/.maestro/bin:$PATH"

if [ -f ".env" ]; then
  eval "$(grep -E '^(APPLE_TEAM_ID|MAESTRO_WDA_BUNDLE_ID)=' .env 2>/dev/null || true)"
fi
export MAESTRO_WDA_BUNDLE_ID="${MAESTRO_WDA_BUNDLE_ID:-dev.yongliu.WebDriverAgentRunner}"
TEAM_ID="${APPLE_TEAM_ID:-G2CZHBTNV9}"

mkdir -p logs reports/recorder_session

if curl -sf http://localhost:9900/health >/dev/null 2>&1; then
  for port in 8386 8432; do
    if curl -sf "http://localhost:${port}/status" >/dev/null 2>&1; then
      echo "✅ serve + WDA 已在运行 (9900 / ${port})"
      exit 0
    fi
  done
fi

echo "=== 启动测试服务（serve + WDA）==="
echo "Team ID : $TEAM_ID"
echo ""

for port in 9900 8386 9100; do
  lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null || true
done
pkill -f "maestro-runner.*serve" 2>/dev/null || true
sleep 2

nohup maestro-runner --platform ios --team-id "$TEAM_ID" serve --port 9900 \
  --output reports/recorder_session >> logs/maestro-serve.log 2>&1 &
echo $! > logs/maestro-serve.pid
disown

echo "⏳ 等待 serve + WDA..."
for i in $(seq 1 90); do
  if curl -sf http://localhost:9900/health >/dev/null 2>&1; then
    for port in 8386 8432; do
      if curl -sf "http://localhost:${port}/status" >/dev/null 2>&1; then
        echo "✅ 就绪: serve :9900, WDA :${port}"
        exit 0
      fi
    done
  fi
  sleep 2
done

echo "❌ 启动超时，查看 logs/maestro-serve.log"
exit 1
