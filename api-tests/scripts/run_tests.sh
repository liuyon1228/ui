#!/usr/bin/env bash
# 接口自动化入口 — 参照 sc-ios-auto-test/scripts/run_pytest.sh
#
# 用法:
#   ./scripts/run_tests.sh
#   ./scripts/run_tests.sh tests/auth -v
#   ./scripts/run_tests.sh -m smoke
#   ./scripts/run_tests.sh --env=staging --base-url=https://api.example.com
set -euo pipefail

cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

export PYTHONPATH="$PROJECT_DIR:${PYTHONPATH:-}"

# 可选：加载 .env 到当前 shell（白名单）
if [[ -f "$PROJECT_DIR/.env" ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%%#*}"
    line="$(echo "$line" | xargs 2>/dev/null || true)"
    [[ -z "$line" || "$line" != *=* ]] && continue
    key="${line%%=*}"
    val="${line#*=}"
    case "$key" in
      TEST_ENV|BASE_URL|REQUEST_TIMEOUT|REQUEST_RETRIES|EC_FIELD|EC_SUCCESS|TEST_PHONE|TEST_PASSWORD|AUTH_TOKEN|REPORT_DIR|HTTP_PROXY|HTTPS_PROXY)
        # 不覆盖已有环境变量
        if [[ -z "${!key:-}" ]]; then
          export "$key=$val"
        fi
        ;;
    esac
  done < "$PROJECT_DIR/.env"
fi

REPORT_DIR="${REPORT_DIR:-$PROJECT_DIR/reports}"
mkdir -p "$REPORT_DIR"
STAMP="$(date +%Y%m%d_%H%M%S)"
HTML_REPORT="$REPORT_DIR/report_${STAMP}.html"
LATEST_HTML="$REPORT_DIR/report.html"

echo "=== SoulChill API 自动化 ==="
echo "PROJECT     : $PROJECT_DIR"
echo "TEST_ENV    : ${TEST_ENV:-staging}"
echo "BASE_URL    : ${BASE_URL:-"(from .env / default)"}"
echo "HTML report : $HTML_REPORT"
echo

# set -e 下需显式兜住非零退出码，否则用例失败时不会归档报告
exit_code=0
python -m pytest \
  --rootdir="$PROJECT_DIR" \
  -c "$PROJECT_DIR/pytest.ini" \
  --tb=short \
  --html="$HTML_REPORT" \
  --self-contained-html \
  "$@" || exit_code=$?

# 无论成败都同步最新报告，便于打开排查
if [[ -f "$HTML_REPORT" ]]; then
  cp -f "$HTML_REPORT" "$LATEST_HTML"
  echo
  echo "报告已生成: $LATEST_HTML"
fi
exit "$exit_code"
