"""Python Case 代码生成器。

生成符合项目 pye2e/ 规范的 Python 测试用例，可直接通过
`./scripts/run_e2e.sh pye2e/tests/<module>/test_xxx.py` 运行。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .base import BaseCodeGen

if TYPE_CHECKING:
    from recorder.recorder import RecordedStep


class PycaseCodeGen(BaseCodeGen):
    name = "pycase"
    _phone_number: str | None = None

    def generate(self, steps: list, app_id: str = "") -> str:
        for s in steps:
            if s.action == "input":
                text = s.params.get("text", "")
                if text.isdigit() and len(text) >= 7:
                    self._phone_number = text
                    break
        return super().generate(steps, app_id)

    def header(self, app_id: str) -> str:
        aid = app_id or "live.soulchill.ios"
        has_sms = self._phone_number is not None
        lines = [
            '"""Recorded by Case Recorder."""',
            "",
            "import time",
            "",
            "import pytest",
        ]
        if has_sms:
            lines.append("import requests")
        lines += [
            "",
            f'APP_ID = "{aid}"',
        ]
        if has_sms:
            lines += [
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
            "def test_recorded(app):",
            '    """录制生成的测试用例。"""',
            "    m = app",
        ]
        return "\n".join(lines)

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
