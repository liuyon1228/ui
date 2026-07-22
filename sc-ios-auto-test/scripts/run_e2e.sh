#!/bin/bash
# ============================================================
# 统一 E2E 测试 - 通过 maestro-runner serve + pytest 运行所有 case
# YAML case 和 Python case 统一由 pytest 调度，串行执行
# 用法:
#   ./scripts/run_e2e.sh                        # 跑全部 (YAML + Python)，默认 iOS
#   ./scripts/run_e2e.sh --platform=android     # Android 真机/模拟器
#   ./scripts/run_e2e.sh -m smoke               # 按 marker/tag 过滤
#   ./scripts/run_e2e.sh -m "not util"          # 排除 util tag
#   ./scripts/run_e2e.sh pye2e/tests/auth/         # 只跑某个模块
#   ./scripts/run_e2e.sh --team-id=XXX          # 指定 Team ID (iOS)
#   ./scripts/run_e2e.sh --platform=android -m smoke
# ============================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
PYE2E_DIR="$PROJECT_DIR/pye2e"

# shellcheck source=_python_env.sh
source "$SCRIPT_DIR/_python_env.sh"
setup_python_env "$PROJECT_DIR"

# shellcheck source=_platform_env.sh
source "$SCRIPT_DIR/_platform_env.sh"
load_project_env "$PROJECT_DIR"

REPORT_DIR="$PROJECT_DIR/reports"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

mkdir -p "$REPORT_DIR/cases" "$REPORT_DIR/batches"

# ── 解析参数 ──────────────────────────────────────────────────
PLATFORM="${MAESTRO_PLATFORM:-ios}"
TEAM_ID="${APPLE_TEAM_ID:-}"
SERVE_PORT=9900
DEVICE_UDID=""
PYTEST_ARGS=()

while [[ $# -gt 0 ]]; do
    case $1 in
        --platform=*) PLATFORM="${1#*=}"; shift ;;
        --platform) PLATFORM="$2"; shift 2 ;;
        --team-id=*) TEAM_ID="${1#*=}"; shift ;;
        --team-id) TEAM_ID="$2"; shift 2 ;;
        --port=*) SERVE_PORT="${1#*=}"; shift ;;
        --device=*) DEVICE_UDID="${1#*=}"; shift ;;
        --device) DEVICE_UDID="$2"; shift 2 ;;
        *) PYTEST_ARGS+=("$1"); shift ;;
    esac
done

setup_platform_env "$PLATFORM" "$PROJECT_DIR"

if [ "$PLATFORM" = "android" ]; then
    # shellcheck source=_ensure_android_drivers.sh
    source "$SCRIPT_DIR/_ensure_android_drivers.sh"
    ensure_android_drivers "$PROJECT_DIR"
fi

if [ "$PLATFORM" = "ios" ] && [ -z "$TEAM_ID" ]; then
    echo "❌ Error: iOS requires APPLE_TEAM_ID. Use --team-id=XXX or set in .env"
    exit 1
fi

if [ -z "$DEVICE_UDID" ]; then
    DEVICE_UDID="$(resolve_device_udid "$PLATFORM")"
fi

echo "🚀 Unified E2E Test Runner (serve + pytest)"
echo "   Platform:   $PLATFORM"
echo "   App ID:     $APP_ID"
echo "   Screenshots: ${CASE_SCREENSHOTS:-1} | Recording: ${CASE_RECORDING:-1} | Step shots: ${CASE_STEP_SCREENSHOTS:-1}"
[ "$PLATFORM" = "ios" ] && echo "   Team ID:    $TEAM_ID"
[ -n "$DEVICE_UDID" ] && echo "   Device:     $DEVICE_UDID"
echo "   Serve port: $SERVE_PORT"
echo "   pytest args: ${PYTEST_ARGS[*]:-<all>}"

SERVE_REPORT_DIR="$(python "$SCRIPT_DIR/_resolve_report_dir.py" ${PYTEST_ARGS[@]+"${PYTEST_ARGS[@]}"})"
IS_BATCH="$(python "$SCRIPT_DIR/_resolve_report_dir.py" --batch ${PYTEST_ARGS[@]+"${PYTEST_ARGS[@]}"})"
if [ "$IS_BATCH" = "1" ]; then
    export SC_BATCH_REPORT=1
    export SC_BATCH_REPORT_DIR="$SERVE_REPORT_DIR"
fi
echo "   Report dir: $SERVE_REPORT_DIR"
if [[ "$SERVE_REPORT_DIR" == *"/reports/cases/"* ]]; then
  echo "   单用例模式: 报告写入 reports/cases/<用例名>/（重跑覆盖）"
else
  echo "   批量模式: 会话报告在 batches/，各用例归档到 reports/cases/<名>/"
fi
echo ""

# ── 启动 UI Server ───────────────────────────────────────────
UI_PORT="${UI_SERVER_PORT:-3100}"

# 避免与录制环境端口冲突
for port in "$SERVE_PORT" "$UI_PORT"; do
    lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null || true
done
sleep 1

echo "🚀 Starting UI Server on port $UI_PORT (platform=$PLATFORM)..."
cd "$PROJECT_DIR/server" && \
    MAESTRO_PLATFORM="$PLATFORM" \
    MAESTRO_SERVE_URL="http://localhost:$SERVE_PORT" \
    UI_SERVER_PORT="$UI_PORT" \
    python -m uvicorn app.main:app --host 0.0.0.0 --port "$UI_PORT" --log-level info &
UI_SERVER_PID=$!
cd "$PROJECT_DIR"

# ── 启动 maestro-runner serve ────────────────────────────────
mkdir -p "$SERVE_REPORT_DIR"
export MAESTRO_SERVE_OUTPUT_DIR="$SERVE_REPORT_DIR"
echo "🚀 Starting maestro-runner serve on port $SERVE_PORT (platform=$PLATFORM)..."
SERVE_ARGS=(--platform "$PLATFORM")
if [ -n "$DEVICE_UDID" ]; then
    SERVE_ARGS+=(--device "$DEVICE_UDID")
fi
if [ "$PLATFORM" = "ios" ]; then
    if [ -n "${MAESTRO_WDA_BUNDLE_ID:-}" ]; then
        export MAESTRO_WDA_BUNDLE_ID
        echo "   WDA Bundle: $MAESTRO_WDA_BUNDLE_ID"
    fi
    SERVE_ARGS+=(--team-id "$TEAM_ID")
fi
SERVE_ARGS+=(serve --port "$SERVE_PORT" --output "$SERVE_REPORT_DIR")
maestro-runner "${SERVE_ARGS[@]}" &
SERVE_PID=$!

cleanup() {
    echo ""
    terminate_pid "$SERVE_PID" "maestro-runner serve"
    terminate_pid "$UI_SERVER_PID" "UI Server"
}
trap cleanup EXIT

# ── 等待服务就绪 ──────────────────────────────────────────────
echo "⏳ Waiting for UI Server..."
for i in {1..10}; do
    if curl -s "http://localhost:$UI_PORT/health" > /dev/null 2>&1; then
        echo "✅ UI Server is ready."
        break
    fi
    sleep 0.5
done

echo "⏳ Waiting for maestro-runner serve..."
for i in {1..120}; do
    if curl -s "http://localhost:$SERVE_PORT/health" > /dev/null 2>&1; then
        echo "✅ maestro-runner serve is ready."
        break
    fi
    if ! kill -0 "$SERVE_PID" 2>/dev/null; then
        echo "❌ maestro-runner serve exited unexpectedly."
        exit 1
    fi
    sleep 1
done

# ── 运行 pytest (YAML + Python 统一调度) ─────────────────────
echo ""
echo "════════════════════════════════════════════════════════"
echo "  Running all E2E tests (YAML flows + Python cases)"
echo "  Platform: $PLATFORM | App: $APP_ID"
echo "════════════════════════════════════════════════════════"
echo ""

cd "$PROJECT_DIR"
CASE_SCREENSHOTS="${CASE_SCREENSHOTS:-1}" \
CASE_RECORDING="${CASE_RECORDING:-1}" \
CASE_STEP_SCREENSHOTS="${CASE_STEP_SCREENSHOTS:-1}" \
MAESTRO_PLATFORM="$PLATFORM" \
MAESTRO_SERVE_URL="http://localhost:$SERVE_PORT" \
APP_ID="$APP_ID" \
MAESTRO_REPORT_DIR="$SERVE_REPORT_DIR" \
MAESTRO_SERVE_OUTPUT_DIR="$SERVE_REPORT_DIR" \
PYTHONPATH="$PYE2E_DIR:${PYTHONPATH:-}" \
python -m pytest \
    --rootdir="$PROJECT_DIR" \
    -c "$PROJECT_DIR/pytest.ini" \
    --tb=short \
    -v -s \
    ${PYTEST_ARGS[@]+"${PYTEST_ARGS[@]}"} || EXIT_CODE=$?

EXIT_CODE=${EXIT_CODE:-0}

echo ""
if [ $EXIT_CODE -eq 0 ]; then
    echo "✅ All E2E tests passed."
else
    echo "❌ E2E tests failed (exit code: $EXIT_CODE)."
fi
echo "   Report dir: $SERVE_REPORT_DIR/"
HTML_PATH="$SERVE_REPORT_DIR/report.html"
if [[ "$SERVE_REPORT_DIR" == *"/reports/cases/"* ]]; then
  if [ -f "$HTML_PATH" ]; then
    echo "   Case HTML:  $HTML_PATH"
    echo "   打开: ./scripts/open_report.sh $(basename "$SERVE_REPORT_DIR")"
  else
    echo "   Case HTML:  (未生成 — 见上方 [report] 日志)"
  fi
elif [ -f "$HTML_PATH" ]; then
  echo "   Batch HTML: $HTML_PATH"
  echo "   打开: ./scripts/open_report.sh --batch $(basename "$SERVE_REPORT_DIR")"
  echo "   各用例报告: reports/cases/"
else
  echo "   HTML:       (未生成 — 见上方 [report] 日志)"
  echo "   各用例报告: reports/cases/"
fi

exit $EXIT_CODE
