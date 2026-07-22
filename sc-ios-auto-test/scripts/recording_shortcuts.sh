#!/usr/bin/env bash
# 录制环境快捷命令 — 在终端执行: source scripts/recording_shortcuts.sh
#
# 用法示例:
#   sc-start          # 一键启动录制环境
#   sc-stop           # 停止所有录制相关服务
#   sc-status         # 查看端口与健康状态
#   sc-open           # 打开 Recorder 页面
#   sc-logs           # 实时查看 maestro + recorder 日志
#   sc-run test_message_tab_filter_display  # 运行已录制用例（不重启 serve）
#   sc-report test_message_tab_filter_display  # 打开用例报告

_SC_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"

sc-start() {
  (cd "$_SC_ROOT" && ./scripts/start_recording.sh "$@")
}

sc-stop() {
  for port in 9900 8282 8386 8432 9100 3200; do
    lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null || true
  done
  pkill -f "maestro-runner.*serve" 2>/dev/null || true
  pkill -f "recorder.app" 2>/dev/null || true
  echo "已停止录制相关服务 (9900/3200/9100 等)"
}

sc-status() {
  echo "=== 录制环境状态 ==="
  local running=0
  for port in 9900 3200 9100 8386; do
    if lsof -tiTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
      echo "  :$port  运行中"
      running=$((running + 1))
    else
      echo "  :$port  空闲"
    fi
  done
  curl -sf http://localhost:9900/health >/dev/null 2>&1 && echo "  maestro  health OK" || echo "  maestro  不可用"
  curl -sf http://localhost:3200/api/device >/dev/null 2>&1 && echo "  recorder health OK" || echo "  recorder 不可用"
  if [ "$running" -eq 0 ]; then
    echo ""
    echo "  → 服务未启动，请运行: sc-start"
  fi
}

sc-open() {
  open "http://localhost:3200/?v=$(date +%s)" 2>/dev/null || echo "Recorder: http://localhost:3200/?v=$(date +%s)"
}

sc-logs() {
  echo "（实时日志，按 Ctrl+C 退出后再运行其他命令）"
  tail -f "$_SC_ROOT/logs/maestro-serve.log" "$_SC_ROOT/logs/recorder.log"
}

_sc_resolve_case() {
  local name="$1"
  if [ -z "$name" ]; then
    echo "pye2e/tests/recorded/test_message_tab_filter_display.py"
    return
  fi
  if [ -f "$name" ] || [[ "$name" == *"/"* ]] || [[ "$name" == *.py ]] || [[ "$name" == *.yaml ]]; then
    echo "$name"
    return
  fi
  local base="$name"
  base="${base%.py}"
  base="${base%.yaml}"
  if [ -f "$_SC_ROOT/pye2e/tests/recorded/${base}.py" ]; then
    echo "pye2e/tests/recorded/${base}.py"
    return
  fi
  local yaml_path=""
  while IFS= read -r candidate; do
    yaml_path="$candidate"
    break
  done < <(
    find "$_SC_ROOT/flows" -name "${base}.yaml" \
      ! -path "*/common/*" ! -path "*/config/*" ! -path "*/debug/*" \
      2>/dev/null | sort
  )
  if [ -n "$yaml_path" ]; then
    echo "${yaml_path#$_SC_ROOT/}"
    return
  fi
  echo "$name"
}

sc-run() {
  local target
  target="$(_sc_resolve_case "${1:-}")"
  [ $# -gt 0 ] && shift
  (cd "$_SC_ROOT" && ./scripts/run_pytest.sh "$target" -v "$@")
}

sc-report() {
  local case_name="${1:-test_message_tab_filter_display}"
  case_name="${case_name%.py}"
  case_name="${case_name##*/}"
  (cd "$_SC_ROOT" && ./scripts/open_report.sh "$case_name")
}

sc-e2e() {
  sc-stop
  (cd "$_SC_ROOT" && ./scripts/run_e2e.sh "$@")
}

sc-keep() {
  (cd "$_SC_ROOT" && ./scripts/keep_alive.sh)
}

echo "录制快捷命令已加载 (项目: $_SC_ROOT)"
echo "  录制: sc-start | sc-stop | sc-status | sc-open | sc-keep | sc-logs"
echo "  用例: sc-run <用例名> | sc-report <用例名> | sc-e2e <用例名>"
echo "        （支持 pye2e/tests/recorded/*.py 与 flows/**/<名>.yaml 短名解析）"
