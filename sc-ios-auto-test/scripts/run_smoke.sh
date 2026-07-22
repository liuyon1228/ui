#!/bin/bash
# ============================================================
# 冒烟测试 - 快速验证核心功能
# ============================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home}"
export PATH="$HOME/.maestro/bin:$JAVA_HOME/bin:$PATH"
export MAESTRO_CLI_NO_ANALYTICS=1

REPORT_DIR="$PROJECT_DIR/reports"
SCREENSHOT_DIR="$PROJECT_DIR/screenshots"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

mkdir -p "$REPORT_DIR" "$SCREENSHOT_DIR"

echo "🔥 Running smoke tests..."
echo "   Timestamp: $TIMESTAMP"
echo "   Reports:   $REPORT_DIR"
echo ""

maestro test \
  --env "$PROJECT_DIR/.env" \
  --format junit \
  --output "$REPORT_DIR/smoke_$TIMESTAMP.xml" \
  --include-tags smoke \
  "$PROJECT_DIR/flows/"

echo ""
echo "✅ Smoke tests completed. Report: $REPORT_DIR/smoke_$TIMESTAMP.xml"
