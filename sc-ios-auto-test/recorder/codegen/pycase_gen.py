"""Python Case 代码生成器。

生成符合项目 pye2e/ 规范的 Python 测试用例，可直接通过
`./scripts/run_e2e.sh pye2e/tests/<module>/test_xxx.py` 运行。
"""

from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from .base import BaseCodeGen, format_case_title_lines, DEFAULT_CASE_EDITOR

_PYE2E = Path(__file__).resolve().parents[2] / "pye2e"
if str(_PYE2E) not in sys.path:
    sys.path.insert(0, str(_PYE2E))
from lib.case_doc import build_pycase_module_header  # noqa: E402

if TYPE_CHECKING:
    from recorder.recorder import RecordedStep

_VALID_FUNC = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def func_name_from_case_slug(slug: str) -> str:
    """从用例文件名 stem 生成 pytest 函数名。"""
    slug = (slug or "").strip()
    if not slug:
        return "test_recorded"
    name = "".join(c if c.isalnum() or c == "_" else "_" for c in slug).strip("_")
    if not name:
        return "test_recorded"
    if not name.startswith("test_"):
        name = f"test_{name}"
    if not _VALID_FUNC.match(name):
        return "test_recorded"
    return name


class PycaseCodeGen(BaseCodeGen):
    name = "pycase"
    _phone_number: str | None = None
    _func_name: str = "test_recorded"
    _case_slug: str = ""

    def generate(
        self,
        steps: list,
        app_id: str = "",
        case_title: str = "",
        case_slug: str = "",
    ) -> str:
        self._current_steps = steps
        self._func_name = func_name_from_case_slug(case_slug)
        self._case_slug = case_slug or self._func_name
        for s in steps:
            if s.action == "input":
                text = s.params.get("text", "")
                if text.isdigit() and len(text) >= 7:
                    self._phone_number = text
                    break
        return super().generate(steps, app_id, case_title)

    def header(self, app_id: str, case_title: str = "") -> str:
        has_sms = self._phone_number is not None
        filename = f"{self._case_slug or self._func_name}.py"
        title_plain = case_title.strip()
        description = (
            f"{title_plain}测试用例" if title_plain else "录制生成的测试用例"
        )
        module_doc = build_pycase_module_header(
            filename,
            description=description,
            case_title=title_plain,
            editor=DEFAULT_CASE_EDITOR,
            last_modified=date.today().isoformat(),
            steps=self._steps_doc_from_recorded(),
            expected="TODO: 补充预期结果",
        )
        lines = [
            module_doc,
            "",
            "import time",
            "",
            "import pytest",
            "from lib.platform_config import APP_ID",
        ]
        if has_sms:
            lines.append("import requests")
        if has_sms:
            lines += [
                "",
                'SMS_API = "https://fproject.immomo.com/inner/admin/why/getSmsVerifyCode"',
                "",
                "",
                "def _get_sms_code(phone: str, retries: int = 3) -> str:",
                "    for i in range(retries):",
                "        time.sleep(1 if i == 0 else 3)",
                "        try:",
                '            resp = requests.get(SMS_API, params={"phone": phone}, timeout=10)',
                "            data = resp.json()",
                '            if data.get("ec") == 0 and data.get("data", {}).get("code"):',
                '                return data["data"]["code"]',
                "        except Exception:",
                "            pass",
                '    pytest.fail("Failed to get SMS code")',
            ]
        lines += [
            "",
            "",
            "@pytest.mark.smoke",
            "@pytest.mark.order(50)",
            f"def {self._func_name}(app):",
            f'    """{self._docstring(case_title)}"""',
            "    m = app",
        ]
        return "\n".join(lines)

    def _steps_doc_from_recorded(self) -> str:
        steps = getattr(self, "_current_steps", None) or []
        lines: list[str] = []
        for i, step in enumerate(steps, 1):
            label = self._describe_recorded_step(step)
            lines.append(f"    {i}. {label}")
        if not lines:
            return "    1. TODO: 根据录制步骤补充"
        return "\n".join(lines)

    @staticmethod
    def _describe_recorded_step(step) -> str:
        action = getattr(step, "action", "")
        params = getattr(step, "params", {}) or {}
        locator = getattr(step, "locator", {}) or {}
        if action == "tap":
            if locator.get("id"):
                return f'点击 id="{locator["id"]}"'
            if locator.get("text"):
                return f'点击文本 "{locator["text"]}"'
            if locator.get("point"):
                return f'点击坐标 {locator["point"]}'
            return "点击元素"
        if action == "assert_visible":
            if locator.get("id"):
                return f'验证可见 id="{locator["id"]}"'
            if locator.get("text"):
                return f'验证可见文本 "{locator["text"]}"'
            return "验证元素可见"
        if action == "input":
            return f'输入文本 "{params.get("text", "")}"'
        if action == "swipe":
            if params.get("direction"):
                return f'滑动方向 {params["direction"]}'
            return "滑动手势"
        if action == "sleep":
            return f'等待 {params.get("seconds", 5)} 秒'
        return action or "操作步骤"

    @staticmethod
    def _docstring(case_title: str) -> str:
        title = case_title.strip()
        if not title:
            return "录制生成的测试用例。"
        text = "\n".join(format_case_title_lines(title))
        return text.replace('"""', '\\"\\"\\"')

    def steps_preamble(self, case_title: str) -> str:
        return ""

    def footer(self) -> str:
        return ""

    def comment(self, text: str) -> str:
        return f"    # {text}"

    # ── tap ──────────────────────────────────────────────

    def code_for_tap(self, step: RecordedStep) -> str:
        idx = self._loc_index(step)
        if self._loc_id(step):
            args = f'id="{self._loc_id(step)}"'
            if idx is not None:
                args += f', index="{idx}"'
            return f"    m.tap({args})"
        if self._loc_text(step):
            return f'    m.tap("{self._loc_text(step)}")'
        if self._loc_point(step):
            return f'    m.tap(point="{self._loc_point(step)}")'
        return self.comment("tap: no locator")

    def code_for_long_press(self, step: RecordedStep) -> str:
        idx = self._loc_index(step)
        if self._loc_id(step):
            args = f'id="{self._loc_id(step)}"'
            if idx is not None:
                args += f', index="{idx}"'
            return f"    m.long_press({args})"
        if self._loc_text(step):
            return f'    m.long_press("{self._loc_text(step)}")'
        if self._loc_point(step):
            return f'    m.long_press(point="{self._loc_point(step)}")'
        return self.comment("longPress: no locator")

    # ── input ────────────────────────────────────────────

    def code_for_input(self, step: RecordedStep) -> str:
        text = step.params.get("text", "")
        if text.isdigit() and 4 <= len(text) <= 6:
            phone = f"966-{self._phone_number}" if self._phone_number else "966-PHONE_NUMBER"
            return (
                f"    # 录制时的验证码: {text} -> 替换为自动获取\n"
                f'    code = _get_sms_code("{phone}")\n'
                f"    m.input_text(code)"
            )
        return f'    m.input_text("{text}")'

    def code_for_erase(self, step: RecordedStep) -> str:
        chars = step.params.get("characters", 50)
        return f"    m.erase_text({chars})"

    def code_for_sleep(self, step: RecordedStep) -> str:
        sec = step.params.get("seconds", 5)
        return f"    time.sleep({sec})"

    # ── gestures ─────────────────────────────────────────

    def code_for_swipe(self, step: RecordedStep) -> str:
        d = step.params.get("direction")
        if d:
            return f'    m.swipe(direction="{d}")'
        start = step.params.get("start", "")
        end = step.params.get("end", "")
        dur = step.params.get("duration", 500)
        return f'    m.swipe(start="{start}", end="{end}", duration={dur})'

    def code_for_scroll(self, step: RecordedStep) -> str:
        d = step.params.get("direction", "DOWN")
        return f'    m.scroll("{d}")'

    def code_for_back(self, _step: RecordedStep) -> str:
        return "    m.back()"

    def code_for_press_key(self, step: RecordedStep) -> str:
        key = step.params.get("key", "Home")
        return f'    m.press_key("{key}")'

    # ── app lifecycle ────────────────────────────────────

    def code_for_launch(self, step: RecordedStep) -> str:
        aid = step.params.get("app_id", "APP_ID")
        return f'    m.launch_app("{aid}")'

    def code_for_stop(self, step: RecordedStep) -> str:
        aid = step.params.get("app_id", "APP_ID")
        return f'    m.stop_app("{aid}")'

    # ── wait / assert ────────────────────────────────────

    def code_for_wait(self, step: RecordedStep) -> str:
        timeout = step.params.get("timeout", 10000)
        if self._loc_id(step):
            return f'    m.wait_for(id="{self._loc_id(step)}", timeout={timeout})'
        if self._loc_text(step):
            return f'    m.wait_for("{self._loc_text(step)}", timeout={timeout})'
        return self.comment("wait: no locator")

    def code_for_assert_visible(self, step: RecordedStep) -> str:
        if self._loc_id(step):
            return f'    m.assert_visible(id="{self._loc_id(step)}")'
        if self._loc_text(step):
            return f'    m.assert_visible("{self._loc_text(step)}")'
        return self.comment("assertVisible: no locator")

    def code_for_assert_not_visible(self, step: RecordedStep) -> str:
        if self._loc_id(step):
            return f'    m.assert_not_visible(id="{self._loc_id(step)}")'
        if self._loc_text(step):
            return f'    m.assert_not_visible("{self._loc_text(step)}")'
        return self.comment("assertNotVisible: no locator")
