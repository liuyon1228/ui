"""Maestro HTML 报告工具 — 方式 A（复用录制 serve）时保证报告不为空。"""

from __future__ import annotations

import html as html_module
import json
import logging
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lib.maestro import Maestro

logger = logging.getLogger(__name__)

DEFAULT_REPORT_DIR = "reports/recorder_session"
CASES_REPORT_ROOT = "reports/cases"
BATCHES_REPORT_ROOT = "reports/batches"
PYTEST_LOCK_FILE = "reports/.pytest_running"
_MIN_HTML_BYTES = 10_000
_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_report_slug(name: str) -> str:
    """目录安全 slug，用于 reports/cases/<slug>/。"""
    slug = name.strip().replace("/", "_").replace("::", "__")
    slug = _SLUG_RE.sub("_", slug).strip("._-")
    return slug or "unnamed_case"


def _split_nodeid(nodeid: str) -> tuple[str, list[str]]:
    file_part, *rest = nodeid.split("::")
    return file_part, rest


def slug_from_nodeid(nodeid: str) -> str:
    """从 pytest nodeid 推导用例报告目录名。

    pye2e/tests/recorded/test_message_tab_filter_display.py::test_xxx -> test_message_tab_filter_display
    flows/recorded/test_foo.yaml::recorded::test_foo -> test_foo
    """
    file_part, node_parts = _split_nodeid(nodeid)
    func_part = node_parts[0] if node_parts else ""
    stem = Path(file_part).stem
    if file_part.endswith((".yaml", ".yml")):
        return sanitize_report_slug(stem)
    if func_part:
        func_base = func_part.split("[", 1)[0]
        if func_base not in ("test_recorded", stem):
            return sanitize_report_slug(f"{stem}__{func_base}")
    return sanitize_report_slug(stem)


def resolve_report_flow_name(node, *, project_root: Path | None = None) -> str:
    """HTML 报告 flow 展示名：优先用例名称，否则回退到短 slug。"""
    from lib.case_title import (
        extract_case_title_from_yaml,
        parse_case_title_from_doc,
        resolve_case_title_from_nodeid,
    )

    func = getattr(node, "function", None) or getattr(node, "obj", None)
    if func is not None and getattr(func, "__doc__", None):
        title = parse_case_title_from_doc(func.__doc__)
        if title:
            return title

    yaml_path = getattr(node, "yaml_path", None)
    if yaml_path is not None:
        title = extract_case_title_from_yaml(Path(yaml_path))
        if title:
            return title
        return getattr(node, "name", slug_from_nodeid(node.nodeid))

    if project_root is not None:
        title = resolve_case_title_from_nodeid(project_root, node.nodeid)
        if title:
            return title

    return slug_from_nodeid(node.nodeid)


def _patch_flow_display_name(flow_data: dict, display_name: str) -> None:
    """将用例名称写入 flow JSON，供 report.html 左侧列表展示。"""
    if not display_name:
        return
    flow_data["name"] = display_name
    flow_data["caseTitle"] = display_name


def _patch_flow_case_slug(flow_data: dict, case_slug: str) -> None:
    """写入用例目录名（如 test_profile_edit_progress_display）。"""
    if not case_slug:
        return
    flow_data["caseSlug"] = case_slug


def slug_from_pytest_argv(argv: list[str]) -> str:
    """从 pytest 命令行参数推导会话/用例报告 slug。"""
    paths: list[str] = []
    for arg in argv:
        if arg.startswith("-"):
            continue
        if ".py" in arg or ".yaml" in arg or arg.startswith(("pye2e/", "flows/")):
            paths.append(arg)

    if len(paths) == 1:
        raw = paths[0].split("::", 1)[0]
        path = Path(raw)
        # 目录批量：用目录名作 batch slug（如 recorded）
        if path.is_dir() or raw.endswith("/"):
            name = path.name or Path(raw.rstrip("/")).name or "batch"
            return sanitize_report_slug(name)
        return slug_from_nodeid(paths[0])

    if len(paths) > 1:
        stems = [Path(p.split("::")[0]).stem for p in paths[:5]]
        return sanitize_report_slug("batch_" + "_".join(stems))

    return sanitize_report_slug(
        f"batch_{datetime.now().astimezone().strftime('%Y%m%d_%H%M%S')}"
    )


def case_report_dir(project_root: Path, slug: str) -> Path:
    return (project_root / CASES_REPORT_ROOT / sanitize_report_slug(slug)).resolve()


def batch_report_dir(project_root: Path, slug: str) -> Path:
    return (project_root / BATCHES_REPORT_ROOT / sanitize_report_slug(slug)).resolve()


def resolve_serve_output_dir(project_root: Path) -> Path:
    """maestro-runner serve --output 目录（flow 原始写入位置）。"""
    import os
    raw = os.environ.get(
        "MAESTRO_SERVE_OUTPUT_DIR",
        os.environ.get("MAESTRO_REPORT_DIR", DEFAULT_REPORT_DIR),
    )
    path = Path(raw)
    if not path.is_absolute():
        path = project_root / path
    return path.resolve()


def resolve_report_dir(project_root: Path) -> Path:
    import os
    raw = os.environ.get("MAESTRO_REPORT_DIR", DEFAULT_REPORT_DIR)
    path = Path(raw)
    if not path.is_absolute():
        path = project_root / path
    return path.resolve()


def get_run_lock_file(project_root: Path) -> Path:
    return project_root / PYTEST_LOCK_FILE


def is_pytest_running(project_root: Path) -> bool:
    return get_run_lock_file(project_root).exists()


def clear_report_artifacts(report_dir: Path) -> None:
    """清空上次报告（保留 maestro-runner.log）。"""
    report_dir.mkdir(parents=True, exist_ok=True)
    for name in ("flows", "assets", "allure-results", "videos"):
        target = report_dir / name
        if target.exists():
            shutil.rmtree(target)
    for name in ("report.json", "report.html", "junit-report.xml"):
        file = report_dir / name
        if file.exists():
            file.unlink()
    (report_dir / "flows").mkdir(parents=True, exist_ok=True)
    logger.info("Cleared report artifacts in %s", report_dir)


def _command_summary(commands: list[dict]) -> dict:
    counts = {"total": len(commands), "passed": 0, "failed": 0, "skipped": 0, "running": 0, "pending": 0}
    for cmd in commands:
        status = cmd.get("status", "pending")
        if status in counts:
            counts[status] += 1
        else:
            counts["pending"] += 1
    return counts


def _flow_status(commands: list[dict]) -> str:
    if any(c.get("status") == "failed" for c in commands):
        return "failed"
    if commands and all(c.get("status") in ("passed", "skipped") for c in commands):
        return "passed"
    return "running"


def load_flows_from_disk(report_dir: Path) -> list[dict]:
    flows: list[dict] = []
    for flow_file in sorted((report_dir / "flows").glob("flow-*.json")):
        try:
            flows.append(json.loads(flow_file.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Skip invalid flow file %s: %s", flow_file, exc)
    return flows


def rebuild_report_index(report_dir: Path, serve_health: dict | None = None) -> bool:
    """从 flows/*.json 重建 report.json 索引。"""
    flow_files = sorted((report_dir / "flows").glob("flow-*.json"))
    if not flow_files:
        return False

    device = {}
    if serve_health:
        device = {
            "id": serve_health.get("deviceId", serve_health.get("udid", "")),
            "name": serve_health.get("device", serve_health.get("deviceName", "")),
            "platform": serve_health.get("platform", "ios"),
            "osVersion": serve_health.get("osVersion", ""),
            "isSimulator": serve_health.get("isSimulator", False),
        }

    now = datetime.now(timezone.utc).astimezone().isoformat()
    flows_index: list[dict] = []
    summary = {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "running": 0, "pending": 0}

    for i, flow_file in enumerate(flow_files):
        try:
            flow = json.loads(flow_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Skip invalid flow file %s: %s", flow_file, exc)
            continue

        commands = flow.get("commands", [])
        status = _flow_status(commands)
        cmd_summary = _command_summary(commands)
        flow_id = flow.get("id", flow_file.stem)

        flows_index.append({
            "index": i,
            "id": flow_id,
            "name": flow.get("name", flow_id),
            "caseSlug": flow.get("caseSlug", ""),
            "sourceFile": flow.get("sourceFile", "pytest"),
            "dataFile": f"flows/{flow_file.name}",
            "assetsDir": f"assets/{flow_id}",
            "status": status,
            "updateSeq": 1,
            "lastUpdated": flow.get("endTime", now),
            "commands": cmd_summary,
            "attempts": 0,
        })

        summary["total"] += 1
        if status in summary:
            summary[status] += 1

    if not flows_index:
        return False

    overall = "failed" if summary["failed"] else "passed"
    report = {
        "version": "1.0.0",
        "updateSeq": 1,
        "status": overall,
        "startTime": flows_index[0].get("lastUpdated", now),
        "endTime": now,
        "lastUpdated": now,
        "device": device,
        "app": {"id": ""},
        "maestroRunner": {"version": "pytest", "driver": "wda"},
        "summary": summary,
        "flows": flows_index,
    }
    (report_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Rebuilt report index: %d flow(s) in %s", len(flows_index), report_dir)
    return True


def _format_duration(ms: int) -> str:
    if ms < 1000:
        return f"{ms}ms"
    return f"{ms / 1000:.1f}s"


def _infer_screenshot_phase(label: str, cmd_type: str) -> str:
    lower = label.lower()
    for phase in ("before", "after", "error"):
        if f"-{phase}" in lower or lower.endswith(phase):
            return phase
    if cmd_type == "takeScreenshot":
        if "step_" in lower:
            return "step"
        return "step"
    return ""


def _is_image_asset(path: Path) -> bool:
    if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
        return True
    if path.suffix:
        return False
    try:
        with path.open("rb") as f:
            head = f.read(8)
        return head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff")
    except OSError:
        return False


def _collect_case_media(
    report_dir: Path,
    case_slug: str | None = None,
    *,
    flow_id: str | None = None,
) -> dict:
    """收集用例报告中的录屏与截图资源（含无扩展名的 PNG）。

    flow_id: 仅收集该 flow 的 assets/flows（批量报告按用例隔离媒体）。
    """
    videos: list[str] = []
    videos_dir = report_dir / "videos"
    if videos_dir.is_dir():
        batch_prefixed = any("__" in p.name for p in videos_dir.glob("*.mp4"))
        for video_file in sorted(videos_dir.glob("*.mp4")):
            try:
                if video_file.stat().st_size <= 0:
                    continue
            except OSError:
                continue
            name = video_file.name
            # 批量合并后视频名为 {slug}__xxx.mp4，按用例隔离
            if case_slug and batch_prefixed and not name.startswith(f"{case_slug}__"):
                continue
            videos.append(f"videos/{name}")

    screenshots: list[dict] = []
    seen_paths: set[str] = set()
    from_flow_paths: set[str] = set()

    def _add_shot(
        path: str,
        label: str,
        phase: str,
        step: int | None = None,
        *,
        from_flow: bool = False,
    ) -> None:
        if not path or path in seen_paths:
            return
        if flow_id and not path.startswith(f"assets/{flow_id}/"):
            # 其它 flow 的磁盘扫尾一律跳过
            if path.startswith("assets/"):
                return
        seen_paths.add(path)
        if from_flow:
            from_flow_paths.add(path)
        entry: dict = {"path": path, "label": label, "phase": phase}
        if step is not None:
            entry["step"] = step
        screenshots.append(entry)

    for flow_file in sorted((report_dir / "flows").glob("flow-*.json")):
        try:
            flow = json.loads(flow_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        this_id = flow.get("id") or flow_file.stem
        if flow_id and this_id != flow_id and flow_file.stem != flow_id:
            continue
        for cmd in flow.get("commands", []):
            arts = cmd.get("artifacts") or {}
            cmd_label = cmd.get("label", "")
            cmd_type = cmd.get("type", "")
            step_idx = cmd.get("index")
            for key in ("screenshotBefore", "screenshotAfter"):
                rel = arts.get(key)
                if rel:
                    _add_shot(
                        rel,
                        cmd_label or Path(rel).name,
                        _infer_screenshot_phase(cmd_label, cmd_type),
                        step_idx,
                        from_flow=True,
                    )

    assets_dir = report_dir / "assets"
    if flow_id:
        assets_dir = report_dir / "assets" / flow_id
    if assets_dir.is_dir():
        for asset in sorted(assets_dir.rglob("*")):
            if not asset.is_file() or not _is_image_asset(asset):
                continue
            try:
                rel = asset.relative_to(report_dir).as_posix()
            except ValueError:
                continue
            if rel in seen_paths:
                continue
            stem = asset.stem
            phase = _infer_screenshot_phase(stem, "takeScreenshot")
            _add_shot(rel, stem, phase)

    def _sort_key(item: dict) -> tuple:
        order = {"before": 0, "step": 1, "after": 2, "error": 3}
        step = item.get("step")
        step_key = step if isinstance(step, int) else 999
        return (order.get(item.get("phase", ""), 1), step_key, item.get("label", ""))

    screenshots.sort(key=_sort_key)

    # flow JSON 已收录的截图一律保留；磁盘扫尾再按 slug 防批量/串用例污染
    if case_slug:
        def _belongs_to_case(item: dict) -> bool:
            path = item.get("path", "") or ""
            if path in from_flow_paths:
                return True
            label = item.get("label", "") or ""
            if case_slug in label or case_slug in path:
                # 仍拒绝同时带其它 test_ slug 的路径
                for m in re.finditer(r"test_[A-Za-z0-9_]+", f"{path} {label}"):
                    if m.group(0) != case_slug:
                        return False
                return True
            for m in re.finditer(r"test_[A-Za-z0-9_]+", f"{path} {label}"):
                if m.group(0) != case_slug:
                    return False
            # 已按 flow_id 限定时：未写入本 flow JSON 的 step_* 多为串用例残留
            if flow_id:
                return False
            name = Path(path).name
            return "step_" in name or "step_" in label

        screenshots = [s for s in screenshots if _belongs_to_case(s)]

    return {"videos": videos, "screenshots": screenshots}


def _collect_media_by_flow(report_dir: Path, flows_data: list[dict]) -> list[dict]:
    """按 flow 分别收集媒体，供批量报告切换用例时隔离展示。"""
    if not flows_data:
        return []
    if len(flows_data) == 1:
        slug = flows_data[0].get("caseSlug") or ""
        flow_id = flows_data[0].get("id") or ""
        return [_collect_case_media(report_dir, slug or None, flow_id=flow_id or None)]

    result: list[dict] = []
    for flow in flows_data:
        slug = flow.get("caseSlug") or ""
        flow_id = flow.get("id") or ""
        result.append(
            _collect_case_media(report_dir, slug or None, flow_id=flow_id or None)
        )
    return result


_CASE_MEDIA_CSS = """
        /* sc-case-media-v3: 180px 卡片 + 截图收起按钮 */
        .case-media-section {
            margin: 12px 0 20px;
            padding: 12px 16px;
            border: 1px solid var(--border-color);
            border-radius: 8px;
            background: var(--bg-secondary);
        }
        .case-media-title-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            margin-bottom: 10px;
        }
        .case-media-title {
            font-size: 13px;
            font-weight: 600;
            color: var(--text-primary);
            margin: 0;
        }
        .case-media-toggle {
            flex-shrink: 0;
            border: 1px solid var(--border-color);
            background: var(--bg-primary);
            color: var(--text-secondary);
            border-radius: 6px;
            padding: 4px 10px;
            font-size: 12px;
            cursor: pointer;
            line-height: 1.3;
        }
        .case-media-toggle:hover {
            border-color: var(--accent);
            color: var(--text-primary);
        }
        .case-media-block { margin-bottom: 14px; }
        .case-media-block:last-child { margin-bottom: 0; }
        .case-screenshots-body.collapsed { display: none; }
        .case-video {
            width: 100%;
            max-width: 720px;
            border-radius: 8px;
            background: #000;
        }
        .case-screenshot-grid {
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
        }
        .case-screenshot-card {
            width: 180px;
            border: 1px solid var(--border-color);
            border-radius: 8px;
            overflow: hidden;
            background: var(--bg-primary);
        }
        .case-screenshot-card img {
            width: 100%;
            display: block;
            cursor: zoom-in;
        }
        .case-screenshot-label {
            padding: 6px 8px;
            font-size: 11px;
            color: var(--text-muted);
            word-break: break-all;
        }
        .case-media-subtitle {
            font-size: 12px;
            font-weight: 600;
            color: var(--text-secondary);
            margin: 8px 0 6px;
        }
"""

_FLOW_LABEL_CSS = """
        .flow-case-no {
            display: inline-block;
            font-size: 12px;
            font-weight: 700;
            color: var(--accent);
            letter-spacing: 0.02em;
            margin-bottom: 4px;
            line-height: 1.3;
        }
        .flow-title {
            font-size: 14px;
            font-weight: 600;
            line-height: 1.45;
            color: var(--text-primary);
            word-break: break-word;
        }
        .flow-slug {
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 11px;
            font-weight: 500;
            color: var(--text-muted);
            margin-top: 4px;
            line-height: 1.35;
            word-break: break-all;
        }
        .detail-title .flow-case-no {
            font-size: 14px;
            margin-bottom: 6px;
        }
        .detail-title .flow-title {
            font-size: 18px;
            font-weight: 600;
            line-height: 1.4;
        }
        .detail-title .flow-slug {
            font-size: 12px;
            margin-top: 6px;
        }
"""

_LAYOUT_COMPACT_CSS = """
        /* sc-report-layout-v5: 单用例收起左侧；多用例显示左侧列表 */
        .main-container.layout-single {
            height: auto;
            min-height: calc(100vh - 160px);
        }
        .main-container.layout-single .flow-list {
            display: none;
        }
        .main-container.layout-single .detail-panel {
            flex: 1;
            max-width: 100%;
            padding: 16px 24px 32px;
        }
        .main-container.layout-single .detail-title .flow-slug {
            display: none !important;
        }
        .main-container.layout-single #detail-content.layout-split {
            display: block;
            max-width: 1100px;
        }
        .main-container.layout-single .detail-header {
            margin-bottom: 12px;
        }
        .main-container.layout-single .detail-info {
            margin-bottom: 12px;
        }
        .main-container.layout-single .command-list {
            margin-top: 8px;
        }
        /* 多用例：左侧列表略收窄，详情撑满剩余宽度 */
        .main-container.layout-multi .flow-list {
            width: 320px;
            min-width: 260px;
            flex-shrink: 0;
        }
        .main-container.layout-multi .detail-panel {
            flex: 1;
            min-width: 0;
        }
"""

_LAYOUT_COMPACT_JS = """
<script>
/* sc-report-layout-js-v5 */
(function applyReportLayout() {
    function flowCount() {
        // let reportData 不会挂到 window 上，必须用作用域内的 reportData
        var data = (typeof reportData !== 'undefined') ? reportData : (window.reportData || null);
        if (!data) return 0;
        var flows = (data.index && data.index.flows) || data.flows || [];
        return flows.length;
    }
    function apply() {
        var main = document.querySelector('.main-container');
        var content = document.getElementById('detail-content');
        if (!main) return;
        main.classList.remove('layout-single', 'layout-multi');
        if (flowCount() <= 1) {
            main.classList.add('layout-single');
            if (content && content.style.display !== 'none') {
                content.classList.add('layout-split');
                content.style.display = 'block';
            }
        } else {
            main.classList.add('layout-multi');
            if (content) {
                content.classList.remove('layout-split');
                if (content.style.display === 'grid') content.style.display = 'block';
            }
        }
    }
    var _selectFlow = window.selectFlow;
    if (typeof _selectFlow === 'function') {
        window.selectFlow = function(i) {
            _selectFlow(i);
            apply();
        };
    }
    apply();
    document.addEventListener('DOMContentLoaded', apply);
    setTimeout(apply, 0);
})();
</script>
"""


def _ensure_layout_compact(html: str) -> str:
    """注入或升级单/多用例响应式布局样式与脚本。"""
    v5_marker = "/* sc-report-layout-v5"
    old_markers = (
        "/* sc-report-layout-v5",
        "/* sc-report-layout-v4",
        "/* sc-report-layout-v3",
        "/* sc-report-layout-v2",
        "/* 单用例：收起左侧列表",
    )
    if v5_marker not in html:
        replaced = False
        for old in old_markers:
            if old == v5_marker:
                continue
            if old in html:
                start = html.find(old)
                end = html.find("</style>", start)
                if start >= 0 and end > start:
                    html = html[:start] + _LAYOUT_COMPACT_CSS.strip() + "\n    " + html[end:]
                    replaced = True
                    break
        if not replaced:
            html = html.replace("</style>", _LAYOUT_COMPACT_CSS + "\n    </style>", 1)

    need_js_upgrade = (
        "applyReportLayout" in html
        and "sc-report-layout-js-v5" not in html
    )
    if need_js_upgrade:
        start = html.find("<script>\n(function applyReportLayout()")
        if start < 0:
            start = html.find("<script>\r\n(function applyReportLayout()")
        if start < 0:
            start = html.find("<script>\n/* sc-report-layout-js-")
        if start < 0:
            # 兼容旧注入：script 内第一行就是 IIFE
            start = html.find("(function applyReportLayout()")
            if start >= 0:
                # 回退到最近的 <script>
                script_start = html.rfind("<script>", 0, start)
                if script_start >= 0:
                    start = script_start
        if start >= 0:
            end = html.find("</script>", start)
            if end > start:
                html = html[:start] + _LAYOUT_COMPACT_JS.strip() + html[end + len("</script>") :]
    elif "applyReportLayout" not in html:
        html = html.replace("</body>", _LAYOUT_COMPACT_JS + "\n</body>", 1)
    return html


def _ensure_case_media_styles(html: str) -> str:
    """确保用例媒体样式为 v3（180px 卡片 + 截图收起按钮）。"""
    if "/* sc-case-media-v3:" in html and "case-media-toggle" in html:
        return html

    # 替换已注入的独立媒体 CSS 块（避免误匹配 .main-container...case-media-section）
    start = -1
    for marker in (
        "/* sc-case-media-v3:",
        "/* sc-case-media-v2:",
        "\n        .case-media-section {",
    ):
        idx = html.find(marker)
        if idx < 0:
            continue
        prefix = html[max(0, idx - 80) : idx]
        if "layout-single" in prefix or "layout-multi" in prefix:
            continue
        start = idx
        break

    if start >= 0:
        end = html.find(".case-media-subtitle", start)
        if end >= 0:
            end = html.find("}", end)
            if end > start:
                html = html[:start] + "\n        " + _CASE_MEDIA_CSS.strip() + html[end + 1 :]
            else:
                start = -1
        else:
            start = -1

    if start < 0 and ".case-screenshot-card" not in html:
        html = html.replace("</style>", _CASE_MEDIA_CSS + "\n    </style>", 1)
    elif start < 0 and ("width: 180px" not in html or "case-media-toggle" not in html):
        html = html.replace("</style>", _CASE_MEDIA_CSS + "\n    </style>", 1)

    compact_override = ".case-screenshot-card { width: 96px !important;"
    if compact_override in html:
        ov_start = html.find(compact_override)
        while ov_start > 0 and html[ov_start - 1] in " \t\n":
            ov_start -= 1
        label_pos = html.find(".case-screenshot-label {", ov_start)
        if label_pos > ov_start:
            brace = html.find("}", html.find("}", label_pos) + 1)
            if brace > label_pos:
                html = html[:ov_start] + html[brace + 1 :]
    return html


_OLD_FLOW_LABEL_CSS = re.compile(
    r"        \.flow-slug \{[^}]+\}\s*        \.flow-subtitle \{[^}]+\}",
    re.DOTALL,
)

_DETAIL_TITLE_RENDER_JS = """const detailTitle = document.getElementById('detail-title');
            const titleRaw = flow.caseTitle || flow.name || '';
            let titleText = titleRaw;
            if (titleText.startsWith('用例名称:')) titleText = titleText.slice('用例名称:'.length).trim();
            if (titleText.startsWith('用例名称：')) titleText = titleText.slice('用例名称：'.length).trim();
            // 标题区只要短名称（Allure 风格），截断 docstring 中的测试步骤/预期结果
            const stopMarks = ['测试步骤', '预期结果', '前置条件', '备注'];
            for (const mark of stopMarks) {
                const idx = titleText.indexOf(mark);
                if (idx > 0) { titleText = titleText.slice(0, idx).trim(); break; }
            }
            titleText = (titleText.split(/\\n/)[0] || '').trim();
            const slug = flow.caseSlug || '';
            const hasTitle = titleText && titleText !== slug;
            // sc-detail-title-v2: 批量多用例显示「用例N」
            const flowTotal = (reportData.flows || []).length;
            const caseNoHtml = flowTotal > 1
                ? ('<div class="flow-case-no">用例' + (flowIndex + 1) + '</div>') : '';
            if (hasTitle && slug) {
                detailTitle.innerHTML = caseNoHtml
                    + '<div class="flow-title">' + escapeHtml(titleText) + '</div>'
                    + '<div class="flow-slug">' + escapeHtml(slug) + '</div>';
            } else if (hasTitle) {
                detailTitle.innerHTML = caseNoHtml
                    + '<div class="flow-title">' + escapeHtml(titleText) + '</div>';
            } else if (slug) {
                detailTitle.innerHTML = caseNoHtml
                    + '<div class="flow-slug">' + escapeHtml(slug) + '</div>';
            } else {
                detailTitle.innerHTML = caseNoHtml || '';
                if (!caseNoHtml) detailTitle.textContent = flow.name;
                else detailTitle.innerHTML += '<div class="flow-title">' + escapeHtml(flow.name || '') + '</div>';
            }"""

_OLD_DETAIL_TITLE_RENDER_JS = """const detailTitle = document.getElementById('detail-title');
            if (flow.caseSlug) {
                const titleText = flow.caseTitle || flow.name || flow.caseSlug;
                detailTitle.innerHTML = '<div class="flow-slug">' + escapeHtml(flow.caseSlug) + '</div>'
                    + (titleText && titleText !== flow.caseSlug
                        ? '<div class="flow-subtitle">' + escapeHtml(titleText) + '</div>' : '');
            } else {
                detailTitle.textContent = flow.name;
            }"""


def _ensure_flow_label_styles(html: str) -> str:
    """注入或升级用例标题样式（用例N + 中文名 + 脚本名）。"""
    if _OLD_FLOW_LABEL_CSS.search(html):
        html = _OLD_FLOW_LABEL_CSS.sub(_FLOW_LABEL_CSS.strip(), html, count=1)
    if ".flow-case-no" in html and ".flow-title" in html:
        return html
    if ".flow-title" in html:
        start = html.find(".flow-title {")
        end = html.find(".detail-title .flow-slug", start) if start >= 0 else -1
        if start >= 0 and end > start:
            end = html.find("}", end)
            if end > start:
                return html[:start] + _FLOW_LABEL_CSS.strip() + html[end + 1 :]
    return html.replace("</style>", _FLOW_LABEL_CSS + "\n    </style>", 1)


_CASE_MEDIA_JS = """
        /* sc-case-media-js-start */
        function _resolveCaseMedia() {
            const idx = (typeof selectedFlowIndex === 'number') ? selectedFlowIndex : 0;
            if (reportData.mediaByFlow && reportData.mediaByFlow[idx]) {
                return reportData.mediaByFlow[idx];
            }
            return reportData.media || {};
        }
        function toggleCaseScreenshots() {
            const body = document.getElementById('case-screenshots-body');
            const btn = document.getElementById('case-screenshots-toggle');
            if (!body || !btn) return;
            const collapsed = body.classList.toggle('collapsed');
            btn.textContent = collapsed ? '展开截图' : '收起截图';
            try { localStorage.setItem('sc-case-shots-collapsed', collapsed ? '1' : '0'); } catch (e) {}
        }
        function renderCaseMediaPanel() {
            const panel = document.getElementById('case-media-panel');
            if (!panel) return;
            const media = _resolveCaseMedia();
            const videos = media.videos || [];
            const shots = media.screenshots || [];
            if (!videos.length && !shots.length) {
                panel.style.display = 'none';
                panel.innerHTML = '';
                return;
            }
            const phaseOrder = ['before', 'step', 'after', 'error'];
            const phaseTitle = {before: '运行前', step: '运行中', after: '运行后', error: '失败时'};
            let collapsed = false;
            try { collapsed = localStorage.getItem('sc-case-shots-collapsed') === '1'; } catch (e) {}
            let html = '<div class="case-media-title-row">'
                + '<div class="case-media-title">用例媒体</div>';
            if (shots.length) {
                html += '<button type="button" class="case-media-toggle" id="case-screenshots-toggle"'
                    + ' onclick="toggleCaseScreenshots()">'
                    + (collapsed ? '展开截图' : '收起截图') + '</button>';
            }
            html += '</div>';
            if (videos.length) {
                html += '<div class="case-media-block"><div class="case-media-subtitle">录屏</div>';
                videos.forEach((src) => {
                    html += '<video class="case-video" controls playsinline preload="metadata" src="' + src + '"></video>';
                });
                html += '</div>';
            }
            if (shots.length) {
                html += '<div class="case-media-block"><div class="case-media-subtitle">截图时间线</div>';
                html += '<div id="case-screenshots-body" class="case-screenshots-body'
                    + (collapsed ? ' collapsed' : '') + '">';
                phaseOrder.forEach((phase) => {
                    const group = shots.filter((s) => (s.phase || '') === phase);
                    if (!group.length) return;
                    html += '<div class="case-media-subtitle">' + (phaseTitle[phase] || phase) + '</div>';
                    html += '<div class="case-screenshot-grid">';
                    group.forEach((shot) => {
                        const label = escapeHtml(shot.label || shot.path || '');
                        const step = (shot.step !== undefined && shot.step !== null)
                            ? (' #' + shot.step) : '';
                        html += '<div class="case-screenshot-card">'
                            + '<img src="' + shot.path + '" onclick="openModal(this.src)" title="' + label + '">'
                            + '<div class="case-screenshot-label">' + label + step + '</div>'
                            + '</div>';
                    });
                    html += '</div>';
                });
                const other = shots.filter((s) => phaseOrder.indexOf(s.phase || '') < 0);
                if (other.length) {
                    html += '<div class="case-media-subtitle">其他</div><div class="case-screenshot-grid">';
                    other.forEach((shot) => {
                        const label = escapeHtml(shot.label || shot.path || '');
                        html += '<div class="case-screenshot-card">'
                            + '<img src="' + shot.path + '" onclick="openModal(this.src)" title="' + label + '">'
                            + '<div class="case-screenshot-label">' + label + '</div></div>';
                    });
                    html += '</div>';
                }
                html += '</div></div>';
            }
            panel.innerHTML = html;
            panel.style.display = '';
        }
        /* sc-case-media-js-end */
"""


def _inject_case_media_html(html: str, media: dict | None = None) -> str:
    has_media = bool(
        media
        and (media.get("videos") or media.get("screenshots"))
    )
    # 批量报告可能 media 为空但 mediaByFlow 有数据；只要有面板钩子就注入脚本
    force = "mediaByFlow" in html or has_media or 'id="case-media-panel"' in html

    if not force and not has_media:
        return html

    if ".case-media-section" not in html or "case-media-toggle" not in html:
        html = _ensure_case_media_styles(html)

    marker = '<div class="detail-info" id="detail-info"></div>'
    panel = (
        marker
        + '\n                <div id="case-media-panel" class="case-media-section" style="display:none;"></div>'
    )
    if marker in html and 'id="case-media-panel"' not in html:
        html = html.replace(marker, panel, 1)

    render_hook = "document.getElementById('detail-info').innerHTML = infoHtml;"
    render_with_media = render_hook + "\n            renderCaseMediaPanel();"
    if render_hook in html and "renderCaseMediaPanel();" not in html:
        html = html.replace(render_hook, render_with_media, 1)

    start_marker = "/* sc-case-media-js-start */"
    end_marker = "/* sc-case-media-js-end */"
    if start_marker in html and end_marker in html:
        start = html.find(start_marker)
        end = html.find(end_marker, start)
        if end > start:
            end += len(end_marker)
            # 吞掉前后可能残留的 function 外层空白到下一函数
            html = html[:start] + _CASE_MEDIA_JS.strip() + html[end:]
    elif "function renderCaseMediaPanel()" in html:
        # 升级无 marker 的旧版函数
        start = html.find("function renderCaseMediaPanel()")
        # 向前吞注释
        comment = html.rfind("/*", max(0, start - 80), start)
        if comment >= 0 and "sc-case-media" in html[comment:start]:
            start = comment
        brace = html.find("{", start)
        depth = 0
        pos = brace
        while pos < len(html):
            ch = html[pos]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    pos += 1
                    break
            pos += 1
        html = html[:start] + _CASE_MEDIA_JS.strip() + html[pos:]
    else:
        anchor = "function renderDetail(flowIndex) {"
        if anchor in html:
            html = html.replace(anchor, _CASE_MEDIA_JS.strip() + "\n        " + anchor, 1)

    return html


def _display_case_title(title: str) -> str:
    """报告标题只用短用例名称（参照 Allure title，不含测试步骤/预期结果）。"""
    from .case_title import short_case_title

    short = short_case_title(title)
    if short:
        return short
    text = (title or "").strip()
    return text.splitlines()[0].strip() if text else ""


def _build_flow_label_html(
    slug: str,
    title: str,
    *,
    case_no: int | None = None,
) -> str:
    """中文用例名在上（较大），脚本用例名在下（较小）；批量时加「用例N」。"""
    display_title = _display_case_title(title)
    has_title = bool(display_title) and display_title != slug
    parts: list[str] = []
    if case_no is not None:
        parts.append(f'<div class="flow-case-no">用例{case_no}</div>')
    if has_title:
        parts.append(f'<div class="flow-title">{html_module.escape(display_title)}</div>')
    if slug:
        parts.append(f'<div class="flow-slug">{html_module.escape(slug)}</div>')
    elif not has_title and display_title:
        parts.append(f'<div class="flow-title">{html_module.escape(display_title)}</div>')
    elif not parts:
        parts.append('<div class="flow-slug">unnamed</div>')
    return "\n                            ".join(parts)


def _build_flow_items_html(flows_data: list[dict], flows_index: list[dict]) -> str:
    items: list[str] = []
    multi = len(flows_index) > 1
    for i, entry in enumerate(flows_index):
        flow = flows_data[i] if i < len(flows_data) else {}
        status = entry.get("status", "passed")
        slug = flow.get("caseSlug") or entry.get("caseSlug") or ""
        title = flow.get("caseTitle") or flow.get("name", entry.get("name", f"flow-{i}"))
        case_no = (i + 1) if multi else None
        label_html = _build_flow_label_html(slug, title, case_no=case_no)
        search_name = html_module.escape(
            (f"用例{case_no} " if case_no else "")
            + (_display_case_title(title) or slug or title)
        )
        steps = len(flow.get("commands", []))
        dur = int(flow.get("duration", 0))
        dur_str = _format_duration(dur)
        pct = min(100.0, dur / 1200.0)
        items.append(
            f'                <div class="flow-item {status}"\n'
            f'                     data-flow-index="{i}"\n'
            f'                     data-status="{status}"\n'
            f'                     data-name="{search_name}"\n'
            f'                     data-case-slug="{html_module.escape(slug)}"\n'
            f'                     data-tags=""\n'
            f'                     data-platform=""\n'
            f'                     data-os-version="">\n'
            f'                    <div class="flow-item-header">\n'
            f'                        <span class="status-dot {status}"></span>\n'
            f'                        <div>\n'
            f'                            {label_html}\n'
            f'                        </div>\n'
            f'                    </div>\n'
            f'                    <div class="flow-meta">\n'
            f'                        <span>{steps} steps</span>\n'
            f'                        <div class="duration-bar">\n'
            f'                            <div class="duration-fill" style="width: {pct:.1f}%"></div>\n'
            f'                        </div>\n'
            f'                        <span>{dur_str}</span>\n'
            f'                    </div>\n'
            f'                </div>'
        )
    return "\n".join(items)


def _inject_detail_case_slug(html: str) -> str:
    """详情页：批量显示用例N，中文短名称在上，脚本名在下。"""
    broken = (
        "detailTitle.textContent = flow.name;\n"
        "            }\n"
        "            }"
    )
    fixed = "detailTitle.textContent = flow.name;\n            }"
    if broken in html:
        html = html.replace(broken, fixed, 1)

    if "sc-detail-title-v2" in html:
        return html

    if _OLD_DETAIL_TITLE_RENDER_JS in html:
        return html.replace(_OLD_DETAIL_TITLE_RENDER_JS, _DETAIL_TITLE_RENDER_JS, 1)

    marker = "const detailTitle = document.getElementById('detail-title');"
    if marker in html and ("stopMarks" in html or "titleText.startsWith('用例名称:')" in html):
        start = html.find(marker)
        # 旧短名称版终点不固定：找到 caseNoHtml 缺失时整段替换
        # 扫描到 infoHtml / detail-info 之前的下一语句
        end_candidates = [
            html.find("\n            const status =", start),
            html.find("\n            let infoHtml", start),
            html.find("\n            const infoHtml", start),
            html.find("document.getElementById('detail-info')", start),
        ]
        end_candidates = [e for e in end_candidates if e > start]
        if end_candidates:
            end = min(end_candidates)
            return html[:start] + _DETAIL_TITLE_RENDER_JS + html[end:]

        end_anchor = "detailTitle.textContent = flow.name;"
        end = html.find(end_anchor, start)
        if end > start:
            end = end + len(end_anchor)
            rest = html[end:]
            eaten = 0
            while eaten < 2:
                m = re.match(r"\s*}", rest)
                if not m:
                    break
                rest = rest[m.end() :]
                eaten += 1
            return html[:start] + _DETAIL_TITLE_RENDER_JS + rest

    old = "document.getElementById('detail-title').textContent = flow.name;"
    if old in html:
        return html.replace(old, _DETAIL_TITLE_RENDER_JS, 1)
    return html


def _inject_detail_case_slug_info(html: str) -> str:
    anchor = "'<div class=\"info-item\"><span class=\"info-label\">Status</span>"
    if anchor not in html or "info-label\">Case</span>" in html:
        return html
    return html.replace(
        anchor,
        "'<div class=\"info-item\"><span class=\"info-label\">Case</span><span class=\"info-value\">'"
        " + escapeHtml(flow.caseSlug || '-') + '</span></div>' +\n                "
        + anchor,
        1,
    )


def _inject_flow_items(html: str, items_html: str) -> str:
    """替换 flow-items 内部内容，保留自身闭合标签。"""
    start_marker = '<div class="flow-items" id="flow-items">'
    start = html.find(start_marker)
    if start < 0:
        return html
    content_start = start + len(start_marker)
    depth = 1
    pos = content_start
    while pos < len(html) and depth > 0:
        next_open = html.find("<div", pos)
        next_close = html.find("</div>", pos)
        if next_close < 0:
            return html
        if next_open != -1 and next_open < next_close:
            depth += 1
            pos = next_open + 4
            continue
        depth -= 1
        if depth == 0:
            # 保留 flow-items 自己的 </div>，避免详情面板被吞进左侧列表
            return (
                html[:content_start]
                + "\n"
                + items_html
                + "\n            </div>"
                + html[next_close + len("</div>") :]
            )
        pos = next_close + len("</div>")
    return html


def _repair_main_container_structure(html: str) -> str:
    """修复历史报告中缺失的 flow-list 闭合标签（详情面板误嵌套导致大片留白）。"""
    flow_list_start = html.find('<div class="flow-list">')
    detail_start = html.find('<div class="detail-panel" id="detail-panel">')
    if flow_list_start < 0 or detail_start < 0 or detail_start < flow_list_start:
        return html

    between = html[flow_list_start:detail_start]
    # flow-list 打开后到 detail-panel 之前，净打开数应为 0（列表已正确闭合）
    opens = len(re.findall(r"<div\b", between))
    closes = between.count("</div>")
    if opens <= closes:
        return html

    # 在 detail-panel 前补上缺失的 </div>（通常缺 1 个 = flow-list）
    missing = opens - closes
    patch = ("        </div>\n" * missing) + "\n        "
    return html[:detail_start] + patch + html[detail_start:]


def _update_filter_buttons(html: str, summary: dict) -> str:
    total = summary.get("total", 0)
    passed = summary.get("passed", 0)
    failed = summary.get("failed", 0)
    html = re.sub(
        r'(data-filter="all">)All \(\d+\)',
        rf"\1All ({total})",
        html,
    )
    html = re.sub(
        r'(data-filter="failed">)Failed \(\d+\)',
        rf"\1Failed ({failed})",
        html,
    )
    html = re.sub(
        r'(data-filter="passed">)Passed \(\d+\)',
        rf"\1Passed ({passed})",
        html,
    )
    return html


def _disable_report_polling(html: str) -> str:
    """禁止轮询 report.json（serve 会持续写入空报告覆盖页面）。"""
    return html.replace(
        "if (window.location.protocol !== 'file:' && !isTerminalStatus(reportData.index.status)) {",
        "if (false) { /* polling disabled for pytest reports */",
        1,
    )


def _append_refresh_script(html: str) -> str:
    snippet = """
<script>
updatePieChart();
updateFlowList();
if (reportData.index.flows && reportData.index.flows.length > 0) {
    selectFlow(0);
}
</script>
"""
    if snippet.strip() in html:
        return html
    return html.replace("</body>", snippet + "\n</body>", 1)


def patch_report_html(report_dir: Path, flows_data: list[dict] | None = None) -> bool:
    """将 flows 数据写入 report.html（内嵌数据 + 左侧列表 + 禁用轮询）。"""
    html_path = report_dir / "report.html"
    index_path = report_dir / "report.json"
    if not html_path.exists() or not index_path.exists():
        return False

    flows_data = flows_data if flows_data is not None else load_flows_from_disk(report_dir)
    if not flows_data:
        return False

    index = json.loads(index_path.read_text(encoding="utf-8"))
    flows_index = index.get("flows", [])
    media_by_flow = _collect_media_by_flow(report_dir, flows_data)
    media = media_by_flow[0] if media_by_flow else {"videos": [], "screenshots": []}
    payload: dict = {
        "flows": flows_data,
        "index": index,
        "media": media,
        "mediaByFlow": media_by_flow,
    }
    html = html_path.read_text(encoding="utf-8")

    marker = "let reportData = "
    start = html.find(marker)
    if start < 0:
        return False
    start += len(marker)
    end = html.find(";", start)
    if end < 0:
        return False
    html = html[:start] + json.dumps(payload, ensure_ascii=False) + html[end:]

    items_html = _build_flow_items_html(flows_data, flows_index)
    html = _inject_flow_items(html, items_html)
    html = _repair_main_container_structure(html)
    html = _update_filter_buttons(html, index.get("summary", {}))
    html = _ensure_flow_label_styles(html)
    html = _ensure_layout_compact(html)
    html = _ensure_case_media_styles(html)
    html = _inject_case_media_html(html, media)
    html = _inject_detail_case_slug(html)
    html = _inject_detail_case_slug_info(html)
    html = _disable_report_polling(html)
    html = _append_refresh_script(html)

    html_path.write_text(html, encoding="utf-8")
    logger.info("Patched report.html with %d flow(s)", len(flows_data))
    return True


def report_flow_count(report_dir: Path) -> int:
    flow_files = list((report_dir / "flows").glob("flow-*.json"))
    try:
        data = json.loads((report_dir / "report.json").read_text(encoding="utf-8"))
        total = int(data.get("summary", {}).get("total", 0))
        if total > 0:
            return total
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return len(flow_files)


def rebuild_report_from_disk(
    report_dir: Path,
    serve_health: dict | None = None,
) -> bool:
    """仅从 flows/*.json 重建 report.json + 修补 report.html（不调用 serve generate）。"""
    report_dir = report_dir.resolve()
    flows_data = load_flows_from_disk(report_dir)
    if not flows_data:
        return False

    case_title = ""
    case_slug = ""
    meta_path = report_dir / "case-meta.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            case_title = meta.get("case_title", "")
            case_slug = meta.get("case_slug", "")
        except (json.JSONDecodeError, OSError):
            case_title = ""
            case_slug = ""
    if case_title or case_slug:
        for flow in flows_data:
            if case_title:
                _patch_flow_display_name(flow, case_title)
            if case_slug:
                _patch_flow_case_slug(flow, case_slug)
        for i, flow_file in enumerate(sorted((report_dir / "flows").glob("flow-*.json"))):
            if i < len(flows_data):
                flow_file.write_text(
                    json.dumps(flows_data[i], ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

    if not rebuild_report_index(report_dir, serve_health):
        return False
    return patch_report_html(report_dir, flows_data)


def _ensure_html_template(client: Maestro, report_dir: Path) -> None:
    """确保 report_dir 下有 HTML 模板（从 serve 输出目录复制，而非只调用 generate）。"""
    html_path = report_dir / "report.html"
    if html_path.exists() and html_path.stat().st_size >= _MIN_HTML_BYTES:
        return

    import os
    logger.info("Generating report HTML template via serve")
    client.report_generate()

    candidates: list[Path] = []
    raw_serve = os.environ.get("MAESTRO_SERVE_OUTPUT_DIR", "")
    if raw_serve:
        candidates.append(Path(raw_serve) / "report.html")
    candidates.append(report_dir.parent.parent / "recorder_session" / "report.html")

    for src in candidates:
        try:
            src = src.resolve()
        except OSError:
            continue
        if src.is_file() and src.stat().st_size >= _MIN_HTML_BYTES:
            shutil.copy2(src, html_path)
            logger.info("Copied report HTML template from %s", src)
            return

    raise RuntimeError(f"No report HTML template available for {report_dir}")


def _find_flow_file_for_node(serve_dir: Path, nodeid: str) -> Path | None:
    """在 serve 输出目录中查找与 nodeid 匹配的 flow JSON。"""
    flows_dir = serve_dir / "flows"
    if not flows_dir.is_dir():
        return None
    candidates = sorted(flows_dir.glob("flow-*.json"))
    if not candidates:
        return None
    for flow_file in reversed(candidates):
        try:
            data = json.loads(flow_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        name = data.get("name", "")
        if name == nodeid or nodeid in name or Path(nodeid).stem in name:
            return flow_file
    return candidates[-1]


def _copy_flow_assets(serve_dir: Path, case_dir: Path, flow_id: str) -> None:
    src_assets = serve_dir / "assets" / flow_id
    if src_assets.is_dir():
        dst = case_dir / "assets" / flow_id
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src_assets, dst)


def _copy_case_videos(serve_dir: Path, case_dir: Path, nodeid: str, slug: str) -> list[str]:
    from lib.case_capture import video_name_candidates

    copied: list[str] = []
    serve_videos = serve_dir / "videos"
    if not serve_videos.is_dir():
        return copied

    case_name = ""
    if "::" in nodeid:
        case_name = nodeid.split("::", 1)[-1]

    for candidate in video_name_candidates(nodeid, slug, case_name):
        src_video = serve_videos / f"{candidate}.mp4"
        if not src_video.is_file() or src_video.stat().st_size <= 0:
            continue
        dst_dir = case_dir / "videos"
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst_video = dst_dir / src_video.name
        shutil.copy2(src_video, dst_video)
        copied.append(f"videos/{src_video.name}")
        break
    return copied


def promote_case_report(
    project_root: Path,
    nodeid: str,
    client: "Maestro | None" = None,
) -> Path | None:
    """将 serve 上的 flow 归档到 reports/cases/<用例名>/（同名覆盖）。"""
    from lib.case_title import resolve_case_title_from_nodeid

    slug = slug_from_nodeid(nodeid)
    case_dir = case_report_dir(project_root, slug)
    serve_dir = resolve_serve_output_dir(project_root)
    case_title = resolve_case_title_from_nodeid(project_root, nodeid)

    def _write_flow_with_title(flow_path: Path) -> None:
        if not case_title or not flow_path.is_file():
            return
        try:
            flow_data = json.loads(flow_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Skip patching flow title %s: %s", flow_path, exc)
            return
        _patch_flow_display_name(flow_data, case_title)
        _patch_flow_case_slug(flow_data, slug)
        flow_path.write_text(
            json.dumps(flow_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _case_meta(videos: list[str] | None = None) -> dict:
        meta = {
            "case_slug": slug,
            "nodeid": nodeid,
            "updated_at": datetime.now(timezone.utc).astimezone().isoformat(),
        }
        if case_title:
            meta["case_title"] = case_title
        if videos:
            meta["videos"] = videos
        return meta

    def _write_case_meta(case_path: Path, videos: list[str] | None = None) -> None:
        meta = _case_meta(videos)
        media = _collect_case_media(case_path)
        if media.get("videos") or media.get("screenshots"):
            meta["media"] = media
        case_path.joinpath("case-meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    if client is None:
        from lib.maestro import Maestro
        import os
        client = Maestro(os.environ.get("MAESTRO_SERVE_URL", "http://localhost:9900"))

    if case_dir.resolve() == serve_dir.resolve():
        try:
            finalize_report(client, case_dir)
        except Exception as exc:
            logger.warning("In-place finalize failed for %s: %s", case_dir, exc)
            if not rebuild_report_from_disk(case_dir):
                return None
        for flow_file in (case_dir / "flows").glob("flow-*.json"):
            _write_flow_with_title(flow_file)
        _write_case_meta(case_dir)
        logger.info("Case report saved (in-place): %s", case_dir)
        return case_dir

    flow_file = _find_flow_file_for_node(serve_dir, nodeid)
    if flow_file is None:
        logger.warning("No flow file for %s in %s", nodeid, serve_dir)
        return None

    clear_report_artifacts(case_dir)
    (case_dir / "flows").mkdir(parents=True, exist_ok=True)
    dest_flow = case_dir / "flows" / "flow-000.json"
    shutil.copy2(flow_file, dest_flow)
    _write_flow_with_title(dest_flow)

    try:
        flow_data = json.loads(flow_file.read_text(encoding="utf-8"))
        flow_id = flow_data.get("id", flow_file.stem)
        _copy_flow_assets(serve_dir, case_dir, flow_id)
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Failed to copy assets for %s: %s", nodeid, exc)

    copied_videos = _copy_case_videos(serve_dir, case_dir, nodeid, slug)

    try:
        finalize_report(client, case_dir)
    except Exception as exc:
        logger.error("finalize_report failed for %s: %s", case_dir, exc)
        if not rebuild_report_from_disk(case_dir):
            return None

    _write_case_meta(case_dir, copied_videos or None)

    logger.info("Case report saved: %s (%s)", case_dir, slug)
    return case_dir


def _rewrite_flow_asset_paths(flow_data: dict, old_flow_id: str, new_flow_id: str) -> None:
    prefix_old = f"assets/{old_flow_id}/"
    prefix_new = f"assets/{new_flow_id}/"
    for cmd in flow_data.get("commands", []):
        arts = cmd.get("artifacts") or {}
        for key, value in list(arts.items()):
            if isinstance(value, str) and prefix_old in value:
                arts[key] = value.replace(prefix_old, prefix_new, 1)


def merge_batch_report(
    project_root: Path,
    batch_dir: Path,
    case_slugs: list[str],
    client: "Maestro | None" = None,
) -> Path | None:
    """将多个用例报告合并为一份批量 HTML（reports/batches/<slug>/report.html）。"""
    if not case_slugs:
        logger.warning("merge_batch_report skipped: empty case_slugs")
        return None

    batch_dir = batch_dir.resolve()
    clear_report_artifacts(batch_dir)
    (batch_dir / "flows").mkdir(parents=True, exist_ok=True)

    merged_flows: list[dict] = []
    copied_slugs: list[str] = []

    for index, slug in enumerate(case_slugs):
        case_dir = case_report_dir(project_root, slug)
        flow_files = sorted((case_dir / "flows").glob("flow-*.json"))
        if not flow_files:
            logger.warning("Skip batch merge, no flow for %s", slug)
            continue

        try:
            flow_data = json.loads(flow_files[0].read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Skip batch merge, invalid flow for %s: %s", slug, exc)
            continue

        new_flow_id = f"flow-{index:03d}"
        old_flow_id = flow_data.get("id", flow_files[0].stem)

        src_assets = case_dir / "assets" / old_flow_id
        if src_assets.is_dir():
            dst_assets = batch_dir / "assets" / new_flow_id
            if dst_assets.exists():
                shutil.rmtree(dst_assets)
            shutil.copytree(src_assets, dst_assets)

        case_videos = case_dir / "videos"
        if case_videos.is_dir():
            dst_videos = batch_dir / "videos"
            dst_videos.mkdir(parents=True, exist_ok=True)
            for video in case_videos.glob("*.mp4"):
                shutil.copy2(video, dst_videos / f"{slug}__{video.name}")

        flow_data["id"] = new_flow_id
        _patch_flow_case_slug(flow_data, slug)
        meta_path = case_dir / "case-meta.json"
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                if meta.get("case_title"):
                    _patch_flow_display_name(flow_data, meta["case_title"])
            except (json.JSONDecodeError, OSError):
                pass
        _rewrite_flow_asset_paths(flow_data, old_flow_id, new_flow_id)

        dest_flow = batch_dir / "flows" / f"flow-{index:03d}.json"
        dest_flow.write_text(
            json.dumps(flow_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        merged_flows.append(flow_data)
        copied_slugs.append(slug)

    if not merged_flows:
        logger.warning("merge_batch_report produced no flows")
        return None

    batch_meta = {
        "batch_slug": batch_dir.name,
        "case_slugs": copied_slugs,
        "updated_at": datetime.now(timezone.utc).astimezone().isoformat(),
        "summary": {
            "total": len(merged_flows),
            "passed": sum(1 for f in merged_flows if _flow_status(f.get("commands", [])) == "passed"),
            "failed": sum(1 for f in merged_flows if _flow_status(f.get("commands", [])) == "failed"),
        },
    }
    (batch_dir / "batch-meta.json").write_text(
        json.dumps(batch_meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if client is None:
        from lib.maestro import Maestro
        import os
        client = Maestro(os.environ.get("MAESTRO_SERVE_URL", "http://localhost:9900"))

    try:
        finalize_report(client, batch_dir)
    except Exception as exc:
        logger.error("finalize_report failed for batch %s: %s", batch_dir, exc)
        if not rebuild_report_from_disk(batch_dir):
            return None

    logger.info(
        "Batch report saved: %s (%d case(s))",
        batch_dir,
        len(merged_flows),
    )
    return batch_dir


def list_case_reports(project_root: Path) -> list[dict]:
    """列出 reports/cases/ 下已生成的用例报告。"""
    root = project_root / CASES_REPORT_ROOT
    if not root.is_dir():
        return []
    items: list[dict] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        html = child / "report.html"
        meta_path = child / "case-meta.json"
        meta: dict = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                meta = {}
        updated_at = meta.get("updated_at", "")
        if not updated_at:
            try:
                updated_at = datetime.fromtimestamp(child.stat().st_mtime).astimezone().isoformat()
            except OSError:
                updated_at = ""
        items.append({
            "slug": child.name,
            "path": str(child),
            "has_html": html.is_file() and html.stat().st_size > 0,
            "title": meta.get("case_title", ""),
            "nodeid": meta.get("nodeid", ""),
            "updated_at": updated_at,
        })
    return items


def finalize_report(client: Maestro, report_dir: Path) -> str:
    """生成完整报告：有 flows 时从磁盘重建，避免 serve 空内存覆盖。"""
    report_dir = report_dir.resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    flows_data = load_flows_from_disk(report_dir)

    try:
        health = client.health()
    except Exception:
        health = {}

    _ensure_html_template(client, report_dir)

    if flows_data:
        if not rebuild_report_from_disk(report_dir, health):
            raise RuntimeError(f"Failed to rebuild report from disk: {report_dir}")
    else:
        client.report_generate()

    count = report_flow_count(report_dir)
    if count == 0:
        raise RuntimeError(f"Report is still empty: {report_dir}")
    return str(report_dir)
