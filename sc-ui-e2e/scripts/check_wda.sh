#!/usr/bin/env bash
# 检查外部 WDA 是否就绪（UIcase 方式：Xcode + iproxy）
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f ".env" ]; then
  eval "$(grep -E '^(WDA_HOST|WDA_PORT)=' .env 2>/dev/null || true)"
fi
HOST="${WDA_HOST:-localhost}"
PORT="${WDA_PORT:-8100}"
URL="http://${HOST}:${PORT}/status"
echo "Checking WDA at ${URL} ..."
if curl -sf --max-time 5 "$URL" | grep -qE '"ready"[[:space:]]*:[[:space:]]*true|"state"[[:space:]]*:[[:space:]]*"success"'; then
  echo "✅ WDA ready on port ${PORT}"
  exit 0
fi
echo "❌ WDA not ready on port ${PORT}"
echo ""
echo "请先完成以下步骤："
echo "  1. iPhone USB 连接 Mac，Xcode → Product → Test (WebDriverAgentRunner)"
echo "  2. 另开终端: ./scripts/start_iproxy.sh"
echo "  3. 验证: curl ${URL}"
exit 1
