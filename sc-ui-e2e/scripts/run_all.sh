#!/bin/bash
# ============================================================
# 全量回归测试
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

echo "🚀 Running full regression tests..."
echo "   Timestamp: $TIMESTAMP"
echo "   Reports:   $REPORT_DIR"
echo ""

maestro test \
  --env "$PROJECT_DIR/.env" \
  --format junit \
  --output "$REPORT_DIR/full_$TIMESTAMP.xml" \
  --exclude-tags util,debug \
  "$PROJECT_DIR/flows/"

echo ""
echo "✅ Full regression completed. Report: $REPORT_DIR/full_$TIMESTAMP.xml"
