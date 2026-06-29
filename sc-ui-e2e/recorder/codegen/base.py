"""代码生成器基类 — 模板方法模式。

参考 Appium Inspector 的 `codeFor_{action}` 分发机制：
对 recordedActions 列表中的每个步骤，调用对应的子类方法生成代码片段。

子类只需实现各 `code_for_{action}` 方法和 header/footer。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from recorder.recorder import RecordedStep


class BaseCodeGen:
    """代码生成器抽象基类。"""

    name: str = "base"

    def generate(self, steps: list[RecordedStep], app_id: str = "") -> str:
        parts = [self.header(app_id)]
        for step in steps:
            fn = getattr(self, f"code_for_{step.action}", None)
            if fn:
                parts.append(fn(step))
            else:
                parts.append(self.comment(f"Unsupported action: {step.action}"))
        parts.append(self.footer())
        return "\n".join(p for p in parts if p)

    def header(self, app_id: str) -> str:
        return ""

    def footer(self) -> str:
        return ""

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
