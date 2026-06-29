#!/usr/bin/env bash
# Case 录制控制台启动脚本
#
# 用法:
#   ./scripts/start_recorder.sh [--port 3200] [--maestro-url http://localhost:9900]
#
# 前提:
#   1. maestro-runner serve 已在运行 (默认 :9900)
#      maestro-runner 会自动转发 WDA MJPEG 端口 (9100)
#   2. iPhone 通过 USB 连接

set -euo pipefail
cd "$(dirname "$0")/.."

PORT=3200
MAESTRO_URL="http://localhost:9900"
WDA_PORT_ARG=""

if [ -f ".env" ]; then
  eval "$(grep -E '^WDA_PORT=' .env 2>/dev/null || true)"
fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    --port) PORT="$2"; shift 2 ;;
    --maestro-url) MAESTRO_URL="$2"; shift 2 ;;
    --wda-port) WDA_PORT_ARG="--wda-port $2"; shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

echo "=== Case Recorder ==="
echo "Maestro URL : $MAESTRO_URL"
echo "Recorder    : http://localhost:$PORT"
echo ""

# Check maestro-runner serve
if ! curl -sf "$MAESTRO_URL/health" > /dev/null 2>&1; then
  echo "[WARN] maestro-runner serve not reachable at $MAESTRO_URL"
  echo "       Please start it first: maestro-runner --platform ios serve"
  echo ""
fi

echo "Starting recorder..."
python -m recorder.app --port "$PORT" --maestro-url "$MAESTRO_URL" ${WDA_PORT_ARG:+$WDA_PORT_ARG}
