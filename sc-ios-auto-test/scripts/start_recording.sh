#!/usr/bin/env bash
# 一键启动录制环境：maestro-runner serve + Case Recorder
#
# 用法:
#   ./scripts/start_recording.sh                    # iOS 默认
#   ./scripts/start_recording.sh --platform android # Android 真机/模拟器
#   ./scripts/start_recording.sh --fg               # recorder 前台运行（可看日志）

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# shellcheck source=_platform_env.sh
source "$SCRIPT_DIR/_platform_env.sh"

if [ -f ".env" ]; then
  eval "$(grep -E '^(APPLE_TEAM_ID|MAESTRO_WDA_BUNDLE_ID|WDA_PORT|IOS_DEVICE_UDID|ANDROID_DEVICE_UDID|MAESTRO_PLATFORM)=' .env 2>/dev/null || true)"
fi
export MAESTRO_WDA_BUNDLE_ID="${MAESTRO_WDA_BUNDLE_ID:-dev.yongliu.WebDriverAgentRunner}"
export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="${PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK:-True}"
TEAM_ID="${APPLE_TEAM_ID:-G2CZHBTNV9}"
PLATFORM="${MAESTRO_PLATFORM:-ios}"
DEVICE_UDID=""

FOREGROUND=false
FRESH_CACHE=false
while [[ $# -gt 0 ]]; do
  case "$1" in
    --fg|--foreground) FOREGROUND=true; shift ;;
    --fresh-cache) FRESH_CACHE=true; shift ;;
    --platform=*) PLATFORM="${1#*=}"; shift ;;
    --platform) PLATFORM="$2"; shift 2 ;;
    --device=*) DEVICE_UDID="${1#*=}"; shift ;;
    --device) DEVICE_UDID="$2"; shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

setup_platform_env "$PLATFORM" "$PROJECT_DIR"
export MAESTRO_PLATFORM="$PLATFORM"
export APP_ID

if [ "$PLATFORM" = "android" ]; then
    # shellcheck source=_ensure_android_drivers.sh
    source "$SCRIPT_DIR/_ensure_android_drivers.sh"
    ensure_android_drivers "$PROJECT_DIR"
fi

if [ -z "$DEVICE_UDID" ]; then
  if [ "$PLATFORM" = "android" ]; then
    DEVICE_UDID="${ANDROID_DEVICE_UDID:-}"
  else
    DEVICE_UDID="${IOS_DEVICE_UDID:-}"
  fi
fi

mkdir -p .local/bin logs
# shellcheck source=_python_env.sh
source "$SCRIPT_DIR/_python_env.sh"
setup_python_env "$PROJECT_DIR"

echo "=== 启动录制环境 ==="
echo "Platform    : $PLATFORM"
echo "App ID      : $APP_ID"
if [ "$PLATFORM" = "ios" ]; then
  echo "Team ID     : $TEAM_ID"
  echo "WDA Bundle  : $MAESTRO_WDA_BUNDLE_ID"
fi
if [ -n "$DEVICE_UDID" ]; then
  echo "Device      : $DEVICE_UDID"
fi
echo ""

if [ "$PLATFORM" = "ios" ] && [ -n "$DEVICE_UDID" ]; then
  _online_udids=$(xcrun xctrace list devices 2>/dev/null \
    | sed -n '/== Devices ==/,/== Devices Offline ==/p' \
    | grep -oE '[0-9A-Fa-f]{8}-[0-9A-Fa-f]{16}' || true)
  if ! echo "$_online_udids" | grep -q "$DEVICE_UDID"; then
    echo "❌ 配置的 iOS 设备未连接或离线: $DEVICE_UDID"
    echo ""
    echo "当前在线真机:"
    xcrun xctrace list devices 2>/dev/null \
      | sed -n '/== Devices ==/,/== Devices Offline ==/p' | grep -v '^==' | grep -v '^$' | sed 's/^/  /' || true
    echo ""
    echo "离线设备:"
    xcrun xctrace list devices 2>/dev/null \
      | sed -n '/== Devices Offline ==/,/== Simulators ==/p' | grep -v '^==' | grep -v '^$' | sed 's/^/  /' || true
    echo ""
    echo "处理: USB 连接对应 iPhone 并信任此电脑，或更新 .env 中 IOS_DEVICE_UDID 为在线设备 UDID"
    exit 1
  fi
fi

echo "🧹 清理旧进程..."
for port in 9900 8282 8386 8432 9100 3200; do
  lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null || true
done
pkill -f "maestro-runner.*serve" 2>/dev/null || true
pkill -f "recorder.app" 2>/dev/null || true
if [ "$PLATFORM" = "ios" ]; then
  pkill -f "xcodebuild.*WebDriverAgent" 2>/dev/null || true
fi
sleep 2

if [ "$FRESH_CACHE" = true ] && [ "$PLATFORM" = "ios" ]; then
  echo "🗑️  清理 WDA 构建缓存 (--fresh-cache)..."
  rm -rf cache/wda-builds/
fi

echo "🚀 启动 maestro-runner serve (9900, platform=$PLATFORM)..."
SERVE_ARGS=(maestro-runner --platform "$PLATFORM")
if [ -n "$DEVICE_UDID" ]; then
  SERVE_ARGS+=(--device "$DEVICE_UDID")
fi
if [ "$PLATFORM" = "ios" ]; then
  SERVE_ARGS+=(--team-id "$TEAM_ID")
fi
SERVE_ARGS+=(serve --port 9900 --output reports/recorder_session)
nohup "${SERVE_ARGS[@]}" > logs/maestro-serve.log 2>&1 &
echo $! > logs/maestro-serve.pid
disown

echo "⏳ 等待 maestro-runner 就绪..."
if [ "$PLATFORM" = "ios" ]; then
  echo "   💡 iOS 首次启动 WDA 可能需 5-10 分钟，请耐心等待"
  _WAIT_MAX=300
else
  _WAIT_MAX=60
fi
for i in $(seq 1 "$_WAIT_MAX"); do
  if curl -sf http://localhost:9900/health >/dev/null 2>&1; then
    if [ "$PLATFORM" = "android" ]; then
      if curl -sf http://localhost:9900/source 2>/dev/null | grep -q 'hierarchy\|resource-id'; then
        echo "✅ maestro-runner 就绪 (Android UIAutomator)"
        break
      fi
    else
      echo "✅ maestro-runner 就绪"
      break
    fi
  fi
  if [ "$i" -eq "$_WAIT_MAX" ]; then
    echo "❌ maestro-runner 启动超时，查看 logs/maestro-serve.log"
    if [ -f logs/maestro-serve.log ] && grep -q "WDA build failed\|failed to create driver" logs/maestro-serve.log; then
      _build_log=$(grep -o 'cache/wda-builds[^[:space:]]*build.log' logs/maestro-serve.log | head -1 || true)
      [ -n "$_build_log" ] && [ -f "$_build_log" ] && echo "   WDA 编译日志: $_build_log"
    fi
    exit 1
  fi
  sleep 2
done

PYTHON_BIN="$PROJECT_DIR/.local/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="$(command -v python3 || true)"
fi
if [ -z "$PYTHON_BIN" ]; then
  echo "❌ 找不到 python3，请先安装 Python 3"
  exit 1
fi

if [ "$FOREGROUND" = true ]; then
  echo "🚀 启动 Recorder (前台) → http://localhost:3200"
  exec env MAESTRO_PLATFORM="$PLATFORM" APP_ID="$APP_ID" \
    "$PYTHON_BIN" -m recorder.app --port 3200 --maestro-url http://localhost:9900
fi

echo "🚀 启动 Recorder (3200)..."
nohup env MAESTRO_PLATFORM="$PLATFORM" APP_ID="$APP_ID" \
  "$PYTHON_BIN" -m recorder.app --port 3200 --maestro-url http://localhost:9900 \
  > logs/recorder.log 2>&1 &
echo $! > logs/recorder.pid
disown

echo "⏳ 等待 Recorder HTTP 就绪..."
for i in $(seq 1 20); do
  if curl -sf http://localhost:3200/api/ping >/dev/null 2>&1; then
    echo "✅ Recorder HTTP 已监听: http://localhost:3200"
    break
  fi
  if [ "$i" -eq 20 ]; then
    echo "❌ Recorder 启动超时，查看 logs/recorder.log"
    tail -5 logs/recorder.log 2>/dev/null || true
    exit 1
  fi
  sleep 1
done

echo "⏳ 等待设备会话（后台初始化，可先打开页面）..."
for i in $(seq 1 60); do
  if curl -sf http://localhost:3200/api/ready 2>/dev/null | grep -q '"ready":true'; then
    echo "✅ 设备会话就绪"
    break
  fi
  if [ "$i" -eq 1 ]; then
    echo "   💡 可先访问 http://localhost:3200 ，页面会自动等待设备"
  fi
  if [ "$i" -eq 60 ]; then
    if [ "$PLATFORM" = "android" ]; then
      echo "⚠️  设备会话尚未就绪，请确认 adb devices 有设备并查看 logs/recorder.log"
    else
      echo "⚠️  设备会话尚未就绪，请确认 iPhone 已连接并查看 logs/recorder.log"
    fi
  fi
  sleep 2
done

if curl -sf http://localhost:3200/api/screen/jpeg >/dev/null 2>&1; then
  echo "✅ 设备截图接口正常"
else
  echo "⚠️  设备截图暂不可用（会话可能仍在初始化）"
fi

REC_PID="$(cat logs/recorder.pid 2>/dev/null || true)"
if [ -n "$REC_PID" ] && kill -0 "$REC_PID" 2>/dev/null; then
  echo "✅ Recorder 进程运行中 (PID $REC_PID)"
else
  echo "❌ Recorder 进程已退出，查看 logs/recorder.log"
  exit 1
fi

open "http://localhost:3200/?v=$(date +%s)" 2>/dev/null || true
echo ""
echo "停止服务: for p in 9900 3200; do lsof -tiTCP:\$p -sTCP:LISTEN | xargs kill -9; done"
