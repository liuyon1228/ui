#!/bin/bash
# ============================================================
# 仅运行静态页面测试
# ============================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home}"
export PATH="$HOME/.maestro/bin:$JAVA_HOME/bin:$PATH"
export MAESTRO_CLI_NO_ANALYTICS=1

REPORT_DIR="$PROJECT_DIR/reports"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

mkdir -p "$REPORT_DIR"

echo "📄 Running static page tests..."

maestro test \
  --env "$PROJECT_DIR/.env" \
  --format junit \
  --output "$REPORT_DIR/static_$TIMESTAMP.xml" \
  --include-tags static \
  "$PROJECT_DIR/flows/"

echo ""
echo "✅ Static tests completed. Report: $REPORT_DIR/static_$TIMESTAMP.xml"
