"""代码生成器基类 — 模板方法模式。

参考 Appium Inspector 的 `codeFor_{action}` 分发机制：
对 recordedActions 列表中的每个步骤，调用对应的子类方法生成代码片段。

子类只需实现各 `code_for_{action}` 方法和 header/footer。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .action_names import normalize_action

if TYPE_CHECKING:
    from recorder.recorder import RecordedStep

CASE_TITLE_LABEL = "用例名称"
CASE_EDITOR_LABEL = "编辑人"
DEFAULT_CASE_EDITOR = "your_name"


def format_case_editor_line(editor: str = DEFAULT_CASE_EDITOR) -> str:
    """格式化编辑人行（录制模板默认值可在生成后于代码中修改）。"""
    name = (editor or DEFAULT_CASE_EDITOR).strip() or DEFAULT_CASE_EDITOR
    return f"{CASE_EDITOR_LABEL}: {name}"


def format_case_title_lines(case_title: str) -> list[str]:
    """将用例名称格式化为带「用例名称:」前缀的文本行。"""
    title = case_title.strip()
    if not title:
        return []
    lines = title.splitlines()
    out: list[str] = []
    indent = " " * len(CASE_TITLE_LABEL + ": ")
    for i, line in enumerate(lines):
        if i == 0:
            out.append(f"{CASE_TITLE_LABEL}: {line}" if line else CASE_TITLE_LABEL)
        elif line:
            out.append(f"{indent}{line}")
        else:
            out.append("")
    return out


class BaseCodeGen:
    """代码生成器抽象基类。"""

    name: str = "base"

    def generate(
        self,
        steps: list[RecordedStep],
        app_id: str = "",
        case_title: str = "",
    ) -> str:
        title = case_title.strip()
        parts = [self.header(app_id, title)]
        preamble = self.steps_preamble(title)
        if preamble:
            parts.append(preamble)
        for step in steps:
            fn = getattr(self, f"code_for_{normalize_action(step.action)}", None)
            if fn:
                parts.append(fn(step))
            else:
                parts.append(self.comment(f"Unsupported action: {step.action}"))
        parts.append(self.footer())
        return "\n".join(p for p in parts if p)

    def header(self, app_id: str, case_title: str = "") -> str:
        return ""

    def footer(self) -> str:
        return ""

    def steps_preamble(self, case_title: str) -> str:
        """编辑人 + 用例名称注释块，写在 header 之后、步骤之前。"""
        parts = [self.comment(format_case_editor_line(DEFAULT_CASE_EDITOR))]
        title_lines = format_case_title_lines(case_title)
        if title_lines:
            parts.append("")
            parts.extend(self.comment(line) for line in title_lines)
        return "\n".join(parts)

    def comment(self, text: str) -> str:
        return f"# {text}"

    # ── 通用 locator 提取 ────────────────────────────────

    @staticmethod
    def _loc_id(step: RecordedStep) -> str | None:
        return step.locator.get("id")

    @staticmethod
    def _loc_text(step: RecordedStep) -> str | None:
        return step.locator.get("text")

    @staticmethod
    def _loc_point(step: RecordedStep) -> str | None:
        return step.locator.get("point")

    @staticmethod
    def _loc_index(step: RecordedStep) -> int | None:
        idx = step.locator.get("index")
        return int(idx) if idx is not None else None
