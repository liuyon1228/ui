#!/usr/bin/env bash
# 打开用例 HTML 报告（reports/cases/<用例名>/report.html）
#
# 用法:
#   ./scripts/open_report.sh test_message_tab_filter_display
#   ./scripts/open_report.sh                    # 打开最近更新的用例报告
#   MAESTRO_REPORT_DIR=reports/cases/test_message_tab_filter_display ./scripts/open_report.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"
CASES_ROOT="$PROJECT_DIR/reports/cases"
BATCHES_ROOT="$PROJECT_DIR/reports/batches"
PORT="${REPORT_HTTP_PORT:-8790}"
CASE_NAME="${1:-}"

export PYTHONPATH="$PROJECT_DIR/pye2e:${PYTHONPATH:-}"

if [ "${1:-}" = "--batch" ]; then
  CASE_NAME="${2:-}"
  BATCH_MODE=1
else
  BATCH_MODE=0
fi

if [ "$BATCH_MODE" -eq 1 ] && [ -n "$CASE_NAME" ]; then
  REPORT_DIR="$BATCHES_ROOT/$CASE_NAME"
elif [ -n "$CASE_NAME" ]; then
  REPORT_DIR="$CASES_ROOT/$CASE_NAME"
elif [ -n "${MAESTRO_REPORT_DIR:-}" ]; then
  REPORT_DIR="$MAESTRO_REPORT_DIR"
  if [[ "$REPORT_DIR" != /* ]]; then
    REPORT_DIR="$PROJECT_DIR/$REPORT_DIR"
  fi
else
  REPORT_DIR="$(python3 -c "
from pathlib import Path
from lib.report_utils import list_case_reports
root = Path('.')
items = [i for i in list_case_reports(root) if i['has_html']]
if not items:
    raise SystemExit('no case reports under reports/cases/')
# 按目录 mtime 取最新
items.sort(
    key=lambda i: (
        1 if i.get('updated_at') else 0,
        i.get('updated_at') or Path(i['path']).stat().st_mtime,
    ),
    reverse=True,
)
print(items[0]['path'])
")"
fi

if [ ! -f "$REPORT_DIR/report.html" ]; then
  echo "❌ 报告不存在: $REPORT_DIR/report.html"
  echo ""
  echo "已有用例报告:"
  python3 -c "
from pathlib import Path
from lib.report_utils import list_case_reports
for i in list_case_reports(Path('.')):
    mark = '✓' if i['has_html'] else '✗'
    title = (' (' + i['title'] + ')') if i.get('title') else ''
    print(f\"  [{mark}] {i['slug']}{title}\")
" || echo "  (无)"
  exit 1
fi

python3 -c "
from pathlib import Path
from lib.report_utils import rebuild_report_from_disk
rd = Path('${REPORT_DIR}')
rebuild_report_from_disk(rd)
" 2>/dev/null || true

lsof -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | xargs kill -9 2>/dev/null || true

cd "$REPORT_DIR"
nohup python3 -m http.server "$PORT" > /dev/null 2>&1 &
echo $! > "$PROJECT_DIR/logs/report-http.pid"
disown

sleep 0.5
URL="http://localhost:${PORT}/report.html"
echo "✅ 用例报告: $REPORT_DIR"
echo "   浏览器: $URL"
open "$URL" 2>/dev/null || true
