#!/usr/bin/env bash
# 启动 iproxy 端口转发（WDA 8100 → Mac 8100）
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f ".env" ]; then
  eval "$(grep -E '^(WDA_PORT|IOS_DEVICE_UDID)=' .env 2>/dev/null || true)"
fi
PORT="${WDA_PORT:-8100}"
UDID="${IOS_DEVICE_UDID:-}"
if [ -z "$UDID" ]; then
  UDID=$(xcrun xctrace list devices 2>/dev/null | grep -E 'iPhone.*\([0-9A-F-]{36}\)' | grep -v Simulator | head -1 | sed -E 's/.*\(([0-9A-F-]+)\).*/\1/' || true)
fi
if [ -z "$UDID" ]; then
  echo "❌ 未找到真机 UDID，请在 .env 设置 IOS_DEVICE_UDID"
  exit 1
fi
echo "🚀 iproxy ${PORT} ${PORT} -u ${UDID}"
echo "   保持此终端运行，Ctrl+C 停止"
exec iproxy -u "$UDID" "$PORT" "$PORT"
