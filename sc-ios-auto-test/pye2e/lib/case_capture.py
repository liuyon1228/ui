"""用例级截图 / 录屏能力封装（可通过环境变量开关）。"""

from __future__ import annotations

import logging
import os
import signal
import socket
import subprocess
from contextlib import contextmanager
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Iterator

if TYPE_CHECKING:
    from lib.maestro import Maestro

logger = logging.getLogger(__name__)

_WDA_MJPEG_PORT = 9100


class CapturePhase(str, Enum):
    BEFORE = "before"
    AFTER = "after"
    ERROR = "error"


def _env_bool(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


def screenshots_enabled() -> bool:
    """CASE_SCREENSHOTS=1（默认开启）时自动 / 手动截图写入报告。"""
    return _env_bool("CASE_SCREENSHOTS", True)


def recording_enabled() -> bool:
    """CASE_RECORDING=1（默认开启）时录制用例屏幕视频。"""
    return _env_bool("CASE_RECORDING", True)


def step_screenshots_enabled() -> bool:
    """CASE_STEP_SCREENSHOTS=1 时在 YAML 每个 tap/assert 后自动插入 takeScreenshot。"""
    return _env_bool("CASE_STEP_SCREENSHOTS", True)


_step_screenshot_idx = 0


def reset_step_screenshot_counter() -> None:
    global _step_screenshot_idx
    _step_screenshot_idx = 0


def capture_step_screenshot(m: "Maestro", action: str) -> bool:
    """运行中步骤截图（tap/assert 后）；受 CASE_STEP_SCREENSHOTS 控制。"""
    global _step_screenshot_idx
    if not step_screenshots_enabled():
        return False
    _step_screenshot_idx += 1
    slug = "".join(c if c.isalnum() else "_" for c in action[:48]).strip("_") or "action"
    return capture_case_screenshot(m, f"step_{_step_screenshot_idx:02d}_{slug}")


def phase_label(case_name: str, phase: CapturePhase | str) -> str:
    safe = case_name.replace("/", "_").replace("::", "_")
    if isinstance(phase, CapturePhase):
        phase = phase.value
    return f"{safe}-{phase}"


def capture_case_screenshot(
    m: "Maestro",
    label: str,
    *,
    status: str = "passed",
    force: bool = False,
) -> bool:
    """写入报告截图步骤；默认受 CASE_SCREENSHOTS 控制，force=True 时忽略开关。"""
    if not force and not screenshots_enabled():
        return False
    try:
        m.report_screenshot(label=label, status=status)
        logger.info("Case screenshot captured: %s", label)
        return True
    except Exception as exc:
        logger.warning("Case screenshot failed (%s): %s", label, exc)
        return False


def capture_phase_screenshot(
    m: "Maestro",
    case_name: str,
    phase: CapturePhase | str,
    *,
    status: str = "passed",
) -> bool:
    """用例阶段截图：{case}-before / -after / -error。"""
    return capture_case_screenshot(m, phase_label(case_name, phase), status=status)


def _mjpeg_available() -> bool:
    try:
        sock = socket.create_connection(("localhost", _WDA_MJPEG_PORT), timeout=1)
        sock.close()
        return True
    except (ConnectionRefusedError, TimeoutError, OSError):
        return False


def _safe_case_video_name(case_name: str) -> str:
    return case_name.replace("/", "_").replace("::", "_")


@contextmanager
def screen_recording(report_dir: str | Path | None, case_name: str) -> Iterator[Path | None]:
    """ffmpeg + WDA MJPEG 录屏；yield 输出 mp4 路径（失败时为 None）。"""
    if not recording_enabled():
        yield None
        return

    from lib.platform_config import is_ios

    if not is_ios():
        yield None
        return

    if not report_dir:
        yield None
        return

    report_path = Path(report_dir)
    if not _mjpeg_available():
        logger.debug("MJPEG stream unavailable, skip recording for %s", case_name)
        yield None
        return

    videos_dir = report_path / "videos"
    videos_dir.mkdir(parents=True, exist_ok=True)
    video_path = videos_dir / f"{_safe_case_video_name(case_name)}.mp4"

    cmd = [
        "ffmpeg", "-y",
        "-f", "mjpeg",
        "-i", f"http://localhost:{_WDA_MJPEG_PORT}",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-r", "15",
        "-preset", "ultrafast",
        "-crf", "28",
        str(video_path),
    ]
    proc: subprocess.Popen | None = None
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        logger.info("Screen recording started: %s (pid=%d)", video_path.name, proc.pid)
    except FileNotFoundError:
        logger.warning("ffmpeg not found, skipping screen recording")
        yield None
        return

    try:
        yield video_path
    finally:
        if proc is not None:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        if video_path.exists() and video_path.stat().st_size > 0:
            logger.info(
                "Screen recording saved: %s (%.1f KB)",
                video_path.name,
                video_path.stat().st_size / 1024,
            )
        else:
            logger.warning("Screen recording failed or empty: %s", video_path.name)


def video_name_candidates(nodeid: str, slug: str, case_name: str = "") -> list[str]:
    """匹配 staging videos/ 下文件名的候选列表（用于归档到 case 报告）。"""
    names: list[str] = []
    seen: set[str] = set()

    def _add(name: str) -> None:
        if name and name not in seen:
            seen.add(name)
            names.append(name)

    if case_name:
        _add(_safe_case_video_name(case_name))
    if "::" in nodeid:
        _add(_safe_case_video_name(nodeid.split("::")[-1]))
        tail = nodeid.split("::", 1)[-1]
        _add(_safe_case_video_name(tail))
    _add(slug)
    _add(_safe_case_video_name(nodeid))
    return names


_STEP_SCREENSHOT_PREFIXES = ("- tapOn", "- assertVisible", "- assertNotVisible")


def _step_screenshot_label(command_line: str, step: int, sub_lines: list[str] | None = None) -> str:
    text = command_line.strip()
    for prefix in _STEP_SCREENSHOT_PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
            break
    text = text.lstrip(":").strip()
    if not text and sub_lines:
        for sub in sub_lines:
            sub = sub.strip()
            if sub.startswith("id:"):
                text = sub.split(":", 1)[1].strip().strip('"').strip("'")
                break
            if sub.startswith("point:"):
                text = "point_" + sub.split(":", 1)[1].strip().strip('"').strip("'").replace("%", "pct").replace(",", "_")
                break
    text = text.strip('"').strip("'")[:48]
    slug = "".join(c if c.isalnum() else "_" for c in text).strip("_") or "action"
    return f"step_{step:02d}_{slug}"


def augment_yaml_with_step_screenshots(content: str) -> str:
    """在 YAML flow 的 tap/assert 步骤后插入 takeScreenshot（运行中截图）。"""
    if not step_screenshots_enabled():
        return content

    lines = content.splitlines()
    out: list[str] = []
    step = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.lstrip()
        is_step = any(stripped.startswith(prefix) for prefix in _STEP_SCREENSHOT_PREFIXES)
        out.append(line)
        if is_step:
            step += 1
            sub_lines: list[str] = []
            if stripped.endswith(":") and not stripped.startswith("- takeScreenshot"):
                i += 1
                while i < len(lines) and (lines[i].startswith(" ") or lines[i].startswith("\t")):
                    sub_lines.append(lines[i])
                    out.append(lines[i])
                    i += 1
                i -= 1
            label = _step_screenshot_label(stripped, step, sub_lines or None)
            out.append(f'- takeScreenshot: "{label}"')
        i += 1
    return "\n".join(out)


def prepare_yaml_for_run(yaml_path: Path) -> tuple[str, Path | None]:
    """返回 run_flow 使用的路径；若做了增强则写入临时文件并返回 (path, tmp_path)。"""
    content = yaml_path.read_text(encoding="utf-8")
    augmented = augment_yaml_with_step_screenshots(content)
    if augmented == content:
        return str(yaml_path), None
    tmp = Path(os.environ.get("MAESTRO_REPORT_DIR", "/tmp")) / f".augmented_{yaml_path.stem}.yaml"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(augmented, encoding="utf-8")
    logger.info("Augmented YAML with step screenshots: %s", tmp)
    return str(tmp), tmp
