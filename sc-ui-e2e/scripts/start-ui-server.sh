#!/bin/bash
# ============================================================
# 手动启动 UI 解析 Server (用于调试)
# 用法: ./scripts/start-ui-server.sh
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

if [ -f "$PROJECT_DIR/.env" ]; then
    eval "$(grep -E '^UI_SERVER_PORT=' "$PROJECT_DIR/.env")"
fi

echo "🚀 Starting UI Server on port ${UI_SERVER_PORT:-3100}..."
exec bun run "$PROJECT_DIR/server/ui-server.ts"
