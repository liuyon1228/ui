#!/usr/bin/env bash
# Case 录制控制台启动脚本
#
# 用法:
#   ./scripts/start_recorder.sh [--platform ios|android] [--port 3200]
#
# 前提:
#   1. maestro-runner serve 已在运行 (默认 :9900)
#   2. iOS: iPhone USB 连接；Android: adb devices 可见

set -euo pipefail
cd "$(dirname "$0")/.."

# shellcheck source=_platform_env.sh
source "$(dirname "$0")/_platform_env.sh"

PORT=3200
MAESTRO_URL="http://localhost:9900"
WDA_PORT_ARG=""
PLATFORM="ios"

if [ -f ".env" ]; then
  eval "$(grep -E '^(WDA_PORT|MAESTRO_PLATFORM)=' .env 2>/dev/null || true)"
fi
PLATFORM="${MAESTRO_PLATFORM:-ios}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --port) PORT="$2"; shift 2 ;;
    --maestro-url) MAESTRO_URL="$2"; shift 2 ;;
    --wda-port) WDA_PORT_ARG="--wda-port $2"; shift 2 ;;
    --platform=*) PLATFORM="${1#*=}"; shift ;;
    --platform) PLATFORM="$2"; shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

setup_platform_env "$PLATFORM" "$(pwd)"
export MAESTRO_PLATFORM="$PLATFORM"
export APP_ID

echo "=== Case Recorder ==="
echo "Platform    : $PLATFORM"
echo "App ID      : $APP_ID"
echo "Maestro URL : $MAESTRO_URL"
echo "Recorder    : http://localhost:$PORT"
echo ""

# Check maestro-runner serve
if ! curl -sf "$MAESTRO_URL/health" > /dev/null 2>&1; then
  echo "[WARN] maestro-runner serve not reachable at $MAESTRO_URL"
  echo "       Start with: ./scripts/start_recording.sh --platform $PLATFORM"
  echo ""
fi

echo "Starting recorder..."
python -m recorder.app --port "$PORT" --maestro-url "$MAESTRO_URL" ${WDA_PORT_ARG:+$WDA_PORT_ARG}
