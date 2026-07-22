"""Maestro / UI 动作名 → 录制器内部动作名。

步骤编辑器使用 Maestro YAML 命名（tapOn、assertVisible），
录制 API 使用 snake_case（tap、assert_visible）。导出前统一归一化。
"""

from __future__ import annotations

# Maestro YAML / 步骤编辑器 → recorder 内部 action
ACTION_ALIASES: dict[str, str] = {
    "tapOn": "tap",
    "longPressOn": "long_press",
    "inputText": "input",
    "eraseText": "erase",
    "pressKey": "press_key",
    "launchApp": "launch",
    "stopApp": "stop",
    "assertVisible": "assert_visible",
    "assertNotVisible": "assert_not_visible",
}

# 显式插入类操作：即使用户未点 Start，也应写入步骤列表
FORCE_RECORD_ACTIONS = frozenset({
    "sleep",
    "wait",
    "assert_visible",
    "assert_not_visible",
})


def normalize_action(action: str) -> str:
    """将 Maestro / UI 动作名转为 codegen 可识别的内部名。"""
    return ACTION_ALIASES.get(action, action)
