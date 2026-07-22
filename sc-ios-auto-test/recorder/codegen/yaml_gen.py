"""Maestro YAML Flow 代码生成器。

生成兼容 maestro-runner 的 YAML flow 文件，可直接通过
`maestro-runner test` 或 `./scripts/run_e2e.sh` 运行。
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from .base import BaseCodeGen, DEFAULT_CASE_EDITOR

_PYE2E = Path(__file__).resolve().parents[2] / "pye2e"
if str(_PYE2E) not in sys.path:
    sys.path.insert(0, str(_PYE2E))
from lib.case_doc import build_yaml_case_comments  # noqa: E402

if TYPE_CHECKING:
    from recorder.recorder import RecordedStep


class YamlCodeGen(BaseCodeGen):
    name = "yaml"
    _case_slug: str = ""

    def generate(
        self,
        steps: list,
        app_id: str = "",
        case_title: str = "",
        case_slug: str = "",
    ) -> str:
        self._case_slug = case_slug or "test_recorded"
        return super().generate(steps, app_id, case_title)

    def header(self, app_id: str, case_title: str = "") -> str:
        aid = app_id or "${APP_ID}"
        return (
            f"appId: {aid}\n"
            f"tags:\n"
            f"  - smoke\n"
            f"---\n"
        )

    def steps_preamble(self, case_title: str) -> str:
        filename = f"{self._case_slug}.yaml"
        title_plain = case_title.strip()
        description = (
            f"{title_plain}测试用例" if title_plain else "录制生成的测试用例"
        )
        return build_yaml_case_comments(
            filename,
            description=description,
            case_title=title_plain,
            editor=DEFAULT_CASE_EDITOR,
            last_modified=date.today().isoformat(),
        )

    def footer(self) -> str:
        return ""

    def comment(self, text: str) -> str:
        return f"# {text}"

    # ── tap ──────────────────────────────────────────────

    def code_for_tap(self, step: RecordedStep) -> str:
        idx = self._loc_index(step)
        if self._loc_id(step):
            base = f'- tapOn:\n    id: "{self._loc_id(step)}"'
            if idx is not None:
                base += f"\n    index: {idx}"
            return base
        if self._loc_text(step):
            return f'- tapOn: "{self._loc_text(step)}"'
        if self._loc_point(step):
            return f'- tapOn:\n    point: "{self._loc_point(step)}"'
        return self.comment("tap: no locator")

    def code_for_long_press(self, step: RecordedStep) -> str:
        idx = self._loc_index(step)
        if self._loc_id(step):
            base = f'- longPressOn:\n    id: "{self._loc_id(step)}"'
            if idx is not None:
                base += f"\n    index: {idx}"
            return base
        if self._loc_text(step):
            return f'- longPressOn: "{self._loc_text(step)}"'
        if self._loc_point(step):
            return f'- longPressOn:\n    point: "{self._loc_point(step)}"'
        return self.comment("longPress: no locator")

    # ── input ────────────────────────────────────────────

    def code_for_input(self, step: RecordedStep) -> str:
        text = step.params.get("text", "")
        return f'- inputText: "{text}"'

    def code_for_erase(self, step: RecordedStep) -> str:
        chars = step.params.get("characters", 50)
        return f"- eraseText: {chars}"

    def code_for_sleep(self, step: RecordedStep) -> str:
        sec = step.params.get("seconds", 5)
        ms = int(sec * 1000)
        return f"- waitForAnimationToEnd:\n    timeout: {ms}"

    # ── gestures ─────────────────────────────────────────

    def code_for_swipe(self, step: RecordedStep) -> str:
        d = step.params.get("direction")
        if d:
            return f'- swipe:\n    direction: {d}'
        start = step.params.get("start", "")
        end = step.params.get("end", "")
        dur = step.params.get("duration", 500)
        return (
            f"- swipe:\n"
            f'    start: "{start}"\n'
            f'    end: "{end}"\n'
            f"    duration: {dur}"
        )

    def code_for_scroll(self, step: RecordedStep) -> str:
        d = step.params.get("direction", "DOWN")
        return f"- scroll:\n    direction: {d}"

    def code_for_back(self, _step: RecordedStep) -> str:
        return "- back"

    def code_for_press_key(self, step: RecordedStep) -> str:
        key = step.params.get("key", "Home")
        return f'- pressKey: {key}'

    # ── app lifecycle ────────────────────────────────────

    def code_for_launch(self, step: RecordedStep) -> str:
        aid = step.params.get("app_id", "${APP_ID}")
        return f"- launchApp:\n    appId: {aid}"

    def code_for_stop(self, step: RecordedStep) -> str:
        aid = step.params.get("app_id", "${APP_ID}")
        return f"- stopApp:\n    appId: {aid}"

    # ── wait / assert ────────────────────────────────────

    def code_for_wait(self, step: RecordedStep) -> str:
        timeout = step.params.get("timeout", 10000)
        if self._loc_id(step):
            return (
                f'- extendedWaitUntil:\n'
                f'    visible:\n'
                f'      id: "{self._loc_id(step)}"\n'
                f"    timeout: {timeout}"
            )
        if self._loc_text(step):
            return (
                f'- extendedWaitUntil:\n'
                f'    visible: "{self._loc_text(step)}"\n'
                f"    timeout: {timeout}"
            )
        return self.comment("wait: no locator")

    def code_for_assert_visible(self, step: RecordedStep) -> str:
        if self._loc_id(step):
            return f'- assertVisible:\n    id: "{self._loc_id(step)}"'
        if self._loc_text(step):
            return f'- assertVisible: "{self._loc_text(step)}"'
        return self.comment("assertVisible: no locator")

    def code_for_assert_not_visible(self, step: RecordedStep) -> str:
        if self._loc_id(step):
            return f'- assertNotVisible:\n    id: "{self._loc_id(step)}"'
        if self._loc_text(step):
            return f'- assertNotVisible: "{self._loc_text(step)}"'
        return self.comment("assertNotVisible: no locator")
