#!/usr/bin/env bash
# 方式 A：复用 start_recording.sh 的 serve，单独跑 pytest
# 用例报告归档到 reports/cases/<用例名>/（同名覆盖，异名保留）
#
# 用法:
#   ./scripts/run_pytest.sh pye2e/tests/recorded/test_homepage.py -v
#   ./scripts/run_pytest.sh pye2e/tests/recorded/test_message_tab_filter_display.py -v
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# shellcheck source=_python_env.sh
source "$SCRIPT_DIR/_python_env.sh"
setup_python_env "$PROJECT_DIR"

export MAESTRO_SERVE_URL="${MAESTRO_SERVE_URL:-http://localhost:9900}"
export MAESTRO_SERVE_OUTPUT_DIR="${MAESTRO_SERVE_OUTPUT_DIR:-$PROJECT_DIR/reports/recorder_session}"
export MAESTRO_REPORT_DIR="$MAESTRO_SERVE_OUTPUT_DIR"
export CASE_SCREENSHOTS="${CASE_SCREENSHOTS:-1}"
export CASE_RECORDING="${CASE_RECORDING:-1}"
export CASE_STEP_SCREENSHOTS="${CASE_STEP_SCREENSHOTS:-1}"
export PYTHONPATH="$PROJECT_DIR/pye2e:${PYTHONPATH:-}"

EXPECTED_CASE_DIR="$(python "$SCRIPT_DIR/_resolve_report_dir.py" "$@")"
IS_BATCH="$(python "$SCRIPT_DIR/_resolve_report_dir.py" --batch "$@")"

if [ "$IS_BATCH" -eq 1 ]; then
  export SC_BATCH_REPORT=1
  export SC_BATCH_REPORT_DIR="$EXPECTED_CASE_DIR"
  REPORT_LABEL="批量报告"
else
  unset SC_BATCH_REPORT SC_BATCH_REPORT_DIR 2>/dev/null || true
  REPORT_LABEL="用例报告"
fi

WDA_PORT=""
for port in 8386 8432 8100 8282; do
  if curl -sf "http://localhost:${port}/status" >/dev/null 2>&1; then
    WDA_PORT="$port"
    break
  fi
done

echo "=== 单独跑 pytest（按用例名归档报告）==="
echo "Serve       : $MAESTRO_SERVE_URL"
echo "Serve output: $MAESTRO_SERVE_OUTPUT_DIR"
if [ "$IS_BATCH" -eq 1 ]; then
  echo "Batch report: $EXPECTED_CASE_DIR/report.html"
  echo "Case reports: reports/cases/<用例名>/  (各用例仍单独归档)"
else
  echo "Case report : $EXPECTED_CASE_DIR/  (重跑同名用例会覆盖)"
fi
echo "Screenshots : $CASE_SCREENSHOTS | Recording: $CASE_RECORDING | Step shots: $CASE_STEP_SCREENSHOTS"
echo "WDA port    : ${WDA_PORT:-<not found>}"
echo "Args        : ${*:-<none>}"
echo ""

if ! curl -sf "$MAESTRO_SERVE_URL/health" >/dev/null 2>&1; then
  echo "❌ maestro-runner serve 未就绪，请先运行: ./scripts/start_recording.sh"
  exit 1
fi

if [ -z "$WDA_PORT" ]; then
  echo "❌ WDA 未就绪，请先运行: ./scripts/start_recording.sh"
  exit 1
fi

if [ "$#" -eq 0 ]; then
  echo "❌ 请指定 pytest 参数，例如: pye2e/tests/recorded/test_homepage.py -v"
  exit 1
fi

# 默认保留 Recorder，跑用例时录制页继续连着设备。
# 若录制页自动刷 session 导致「Session does not exist」，可显式暂停：
#   SC_PAUSE_RECORDER=1 ./scripts/run_pytest.sh ...
# 或：SC_PAUSE_RECORDER=1 ./sc run <用例>
_RECORDER_WAS_PAUSED=0
if [ "${SC_PAUSE_RECORDER:-0}" = "1" ]; then
  if lsof -tiTCP:3200 -sTCP:LISTEN >/dev/null 2>&1 || pgrep -f "recorder.app" >/dev/null 2>&1; then
    _RECORDER_WAS_PAUSED=1
    echo "⏸️  暂停 Recorder（SC_PAUSE_RECORDER=1，避免与 pytest 抢 WDA session）..."
    lsof -tiTCP:3200 -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null || true
    pkill -f "recorder.app" 2>/dev/null || true
    sleep 1
  fi
elif lsof -tiTCP:3200 -sTCP:LISTEN >/dev/null 2>&1 || pgrep -f "recorder.app" >/dev/null 2>&1; then
  echo "🔗 保留 Recorder 运行中（跑完后录制页仍可继续用）"
fi

# 预检：maestro 能否对 WDA 下发命令（只探测，不启动 App）
_PRECHECK="$(curl -s -X POST "$MAESTRO_SERVE_URL/source" \
  -H 'Content-Type: application/json' -d '{}' --max-time 45 2>/dev/null || true)"
if echo "$_PRECHECK" | grep -qiE 'Session does not exist|session does not exist'; then
  echo "❌ WDA session 失效（maestro 报 Session does not exist）"
  echo "   请执行: ./sc stop && ./sc start   （确认 iPhone 已连接并解锁）"
  echo "   然后再跑: ./sc run <用例>"
  echo "   若录制页与 pytest 抢 session：SC_PAUSE_RECORDER=1 ./sc run <用例>"
  exit 1
fi

python -m pytest \
  --rootdir="$PROJECT_DIR" \
  -c "$PROJECT_DIR/pytest.ini" \
  --tb=short \
  "$@"
EXIT_CODE=$?

if [ "$_RECORDER_WAS_PAUSED" -eq 1 ]; then
  echo ""
  echo "ℹ️  Recorder 已在跑用例前暂停。需要录制时请执行: ./sc start"
fi

CASE_HTML="$EXPECTED_CASE_DIR/report.html"
echo ""
if [ "$EXIT_CODE" -eq 0 ] && [ -f "$CASE_HTML" ]; then
  echo "✅ 测试通过"
  if [ "$IS_BATCH" -eq 1 ]; then
    echo "   批量报告: $CASE_HTML"
    echo "   打开报告: ./scripts/open_report.sh --batch $(basename "$EXPECTED_CASE_DIR")"
  else
    echo "   用例报告: $CASE_HTML"
    echo "   打开报告: ./scripts/open_report.sh $(basename "$EXPECTED_CASE_DIR")"
  fi
elif [ "$EXIT_CODE" -eq 0 ]; then
  echo "⚠️  测试通过但${REPORT_LABEL}未生成，请检查上方 [report] 日志"
  EXIT_CODE=2
else
  echo "❌ 测试失败 (exit $EXIT_CODE)"
  if [ -f "$CASE_HTML" ]; then
    if [ "$IS_BATCH" -eq 1 ]; then
      echo "   批量报告: $CASE_HTML"
    else
      echo "   用例报告: $CASE_HTML"
    fi
  fi
fi

exit "$EXIT_CODE"
