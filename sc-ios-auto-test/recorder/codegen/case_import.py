"""将已保存的 YAML / Python 用例反向解析为录制器步骤。"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

import yaml

from .action_names import normalize_action
from .base import CASE_TITLE_LABEL

_CASE_TITLE_RE = re.compile(
    rf"^{re.escape(CASE_TITLE_LABEL)}:\s*(.+)$",
    re.MULTILINE,
)


def extract_case_title(content: str, fmt: str) -> str:
    """从文件内容提取用例名称。"""
    if fmt == "yaml":
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                title = _case_title_from_text(stripped.lstrip("#").strip())
                if title:
                    return title
        return _case_title_from_text(content)

    try:
        tree = ast.parse(content)
    except SyntaxError:
        return _case_title_from_text(content)

    if tree.body and isinstance(tree.body[0], ast.Expr):
        val = tree.body[0].value
        if isinstance(val, ast.Constant) and isinstance(val.value, str):
            title = _case_title_from_text(val.value)
            if title:
                return title

    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            doc = ast.get_docstring(node) or ""
            title = _case_title_from_text(doc)
            if title:
                return title
    return _case_title_from_text(content)


def _case_title_from_text(text: str) -> str:
    m = _CASE_TITLE_RE.search(text)
    return m.group(1).strip() if m else ""


def import_case_file(path: Path) -> dict[str, Any]:
    """读取用例文件并返回 steps、case_title、app_id、warnings。"""
    content = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix in (".yaml", ".yml"):
        return _import_yaml(content)
    if suffix == ".py":
        return _import_python(content)
    raise ValueError(f"Unsupported case file type: {path.suffix}")


def _import_yaml(content: str) -> dict[str, Any]:
    header: dict[str, Any] = {}
    steps_part = content
    if "---" in content:
        header_text, steps_part = content.split("---", 1)
        loaded = yaml.safe_load(header_text)
        header = loaded if isinstance(loaded, dict) else {}

    raw_steps = yaml.safe_load(steps_part)
    if raw_steps is None:
        raw_steps = []
    if not isinstance(raw_steps, list):
        raise ValueError("YAML flow steps must be a list")

    steps: list[dict[str, Any]] = []
    warnings: list[str] = []
    for item in raw_steps:
        if item is None:
            continue
        if not isinstance(item, dict) or len(item) != 1:
            warnings.append(f"Skipped unsupported YAML step: {item!r}")
            continue
        action_key, value = next(iter(item.items()))
        try:
            step = _yaml_step_to_recorded(action_key, value)
        except ValueError as exc:
            warnings.append(str(exc))
            continue
        if step:
            steps.append(step)

    return {
        "steps": steps,
        "case_title": extract_case_title(content, "yaml"),
        "app_id": str(header.get("appId") or ""),
        "warnings": warnings,
    }


def _yaml_step_to_recorded(action_key: str, value: Any) -> dict[str, Any] | None:
    action = normalize_action(action_key)

    if action == "tap":
        return {"action": "tap", "locator": _yaml_locator(value), "params": {}}
    if action == "long_press":
        return {"action": "long_press", "locator": _yaml_locator(value), "params": {}}
    if action == "input":
        return {"action": "input", "locator": {}, "params": {"text": str(value or "")}}
    if action == "erase":
        return {"action": "erase", "locator": {}, "params": {"characters": int(value or 50)}}
    if action == "sleep":
        timeout_ms = 5000
        if isinstance(value, dict):
            timeout_ms = int(value.get("timeout") or timeout_ms)
        return {"action": "sleep", "locator": {}, "params": {"seconds": timeout_ms / 1000.0}}
    if action == "swipe":
        params: dict[str, Any] = {}
        if isinstance(value, dict):
            if value.get("direction"):
                params["direction"] = str(value["direction"])
            if value.get("start"):
                params["start"] = str(value["start"])
            if value.get("end"):
                params["end"] = str(value["end"])
            if value.get("duration") is not None:
                params["duration"] = int(value["duration"])
        return {"action": "swipe", "locator": {}, "params": params}
    if action == "scroll":
        direction = "DOWN"
        if isinstance(value, dict) and value.get("direction"):
            direction = str(value["direction"])
        return {"action": "scroll", "locator": {}, "params": {"direction": direction}}
    if action == "press_key":
        key = str(value or "Home")
        if key == "Home":
            return {"action": "back", "locator": {}, "params": {}}
        return {"action": "press_key", "locator": {}, "params": {"key": key}}
    if action == "launch":
        app_id = ""
        if isinstance(value, dict):
            app_id = str(value.get("appId") or "")
        return {"action": "launch", "locator": {}, "params": {"app_id": app_id}}
    if action == "stop":
        app_id = ""
        if isinstance(value, dict):
            app_id = str(value.get("appId") or "")
        return {"action": "stop", "locator": {}, "params": {"app_id": app_id}}
    if action == "assert_visible":
        return {"action": "assert_visible", "locator": _yaml_locator(value), "params": {}}
    if action == "assert_not_visible":
        return {"action": "assert_not_visible", "locator": _yaml_locator(value), "params": {}}
    if action_key == "extendedWaitUntil":
        locator, timeout = _yaml_wait_locator(value)
        return {"action": "wait", "locator": locator, "params": {"timeout": timeout}}
    if action_key == "waitForAnimationToEnd":
        timeout_ms = 5000
        if isinstance(value, dict):
            timeout_ms = int(value.get("timeout") or timeout_ms)
        return {"action": "sleep", "locator": {}, "params": {"seconds": timeout_ms / 1000.0}}

    raise ValueError(f"Unsupported YAML action: {action_key}")


def _yaml_locator(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        return {"text": value}
    if not isinstance(value, dict):
        return {}
    locator: dict[str, Any] = {}
    if value.get("id") is not None:
        locator["id"] = str(value["id"])
    if value.get("text") is not None:
        locator["text"] = str(value["text"])
    if value.get("point") is not None:
        locator["point"] = str(value["point"])
    if value.get("index") is not None:
        locator["index"] = int(value["index"])
    return locator


def _yaml_wait_locator(value: Any) -> tuple[dict[str, Any], int]:
    timeout = 10000
    locator: dict[str, Any] = {}
    if isinstance(value, dict):
        timeout = int(value.get("timeout") or timeout)
        visible = value.get("visible")
        if isinstance(visible, str):
            locator["text"] = visible
        elif isinstance(visible, dict):
            locator = _yaml_locator(visible)
    return locator, timeout


def _import_python(content: str) -> dict[str, Any]:
    tree = ast.parse(content)
    func = _find_recorded_test_function(tree)
    if func is None:
        raise ValueError("No test_* function with m.* steps found")

    steps: list[dict[str, Any]] = []
    warnings: list[str] = []
    for stmt in func.body:
        parsed = _python_stmt_to_step(stmt, warnings)
        if parsed:
            steps.append(parsed)

    return {
        "steps": steps,
        "case_title": extract_case_title(content, "python"),
        "app_id": "",
        "warnings": warnings,
    }


def _find_recorded_test_function(tree: ast.Module) -> ast.FunctionDef | None:
    candidates = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]
    if not candidates:
        return None

    def score(func: ast.FunctionDef) -> int:
        return sum(1 for stmt in func.body if _python_stmt_to_step(stmt, []) is not None)

    return max(candidates, key=score)


def _python_stmt_to_step(stmt: ast.stmt, warnings: list[str]) -> dict[str, Any] | None:
    if isinstance(stmt, ast.Assign):
        return None
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        call = stmt.value
        if _is_time_sleep(call):
            sec = _const_value(call.args[0]) if call.args else None
            if sec is None:
                warnings.append("Skipped time.sleep with non-literal argument")
                return None
            return {"action": "sleep", "locator": {}, "params": {"seconds": float(sec)}}
        if _is_m_call(call):
            return _python_call_to_step(call, warnings)
        return None
    if isinstance(stmt, (ast.If, ast.For, ast.While, ast.With, ast.Try)):
        warnings.append(f"Skipped nested block: {type(stmt).__name__}")
    return None


def _is_time_sleep(call: ast.Call) -> bool:
    func = call.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "sleep"
        and isinstance(func.value, ast.Name)
        and func.value.id == "time"
    )


def _is_m_call(call: ast.Call) -> bool:
    return isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and call.func.value.id == "m"


def _python_call_to_step(call: ast.Call, warnings: list[str]) -> dict[str, Any] | None:
    method = call.func.attr
    kwargs = {kw.arg: _const_value(kw.value) for kw in call.keywords if kw.arg}
    if any(v is None for v in kwargs.values()):
        warnings.append(f"Skipped {method}(...) with non-literal arguments")
        return None

    pos_args = [_const_value(arg) for arg in call.args]
    if any(v is None for v in pos_args):
        warnings.append(f"Skipped {method}(...) with non-literal arguments")
        return None

    if method == "tap":
        locator: dict[str, Any] = {}
        if "id" in kwargs:
            locator["id"] = str(kwargs["id"])
        if "index" in kwargs:
            locator["index"] = int(kwargs["index"])
        if "point" in kwargs:
            locator["point"] = str(kwargs["point"])
        if pos_args and "text" not in locator and "id" not in locator:
            locator["text"] = str(pos_args[0])
        return {"action": "tap", "locator": locator, "params": {}}
    if method == "long_press":
        locator = {}
        if "id" in kwargs:
            locator["id"] = str(kwargs["id"])
        if "index" in kwargs:
            locator["index"] = int(kwargs["index"])
        if "point" in kwargs:
            locator["point"] = str(kwargs["point"])
        if pos_args:
            locator["text"] = str(pos_args[0])
        return {"action": "long_press", "locator": locator, "params": {}}
    if method == "input_text":
        text = str(kwargs.get("text") or (pos_args[0] if pos_args else ""))
        return {"action": "input", "locator": {}, "params": {"text": text}}
    if method == "erase_text":
        chars = int(kwargs.get("characters") or (pos_args[0] if pos_args else 50))
        return {"action": "erase", "locator": {}, "params": {"characters": chars}}
    if method == "swipe":
        params: dict[str, Any] = {}
        for key in ("direction", "start", "end", "duration"):
            if key in kwargs:
                params[key] = kwargs[key]
        return {"action": "swipe", "locator": {}, "params": params}
    if method == "scroll":
        direction = str(kwargs.get("direction") or (pos_args[0] if pos_args else "DOWN"))
        return {"action": "scroll", "locator": {}, "params": {"direction": direction}}
    if method == "back":
        return {"action": "back", "locator": {}, "params": {}}
    if method == "press_key":
        key = str(kwargs.get("key") or (pos_args[0] if pos_args else "Home"))
        if key == "Home":
            return {"action": "back", "locator": {}, "params": {}}
        return {"action": "press_key", "locator": {}, "params": {"key": key}}
    if method == "launch_app":
        app_id = str(kwargs.get("app_id") or (pos_args[0] if pos_args else ""))
        return {"action": "launch", "locator": {}, "params": {"app_id": app_id}}
    if method == "stop_app":
        app_id = str(kwargs.get("app_id") or (pos_args[0] if pos_args else ""))
        return {"action": "stop", "locator": {}, "params": {"app_id": app_id}}
    if method == "wait_for":
        locator: dict[str, Any] = {}
        timeout = int(kwargs.get("timeout") or 10000)
        if "id" in kwargs:
            locator["id"] = str(kwargs["id"])
        elif pos_args:
            locator["text"] = str(pos_args[0])
        return {"action": "wait", "locator": locator, "params": {"timeout": timeout}}
    if method == "assert_visible":
        locator = {}
        if "id" in kwargs:
            locator["id"] = str(kwargs["id"])
        elif pos_args:
            locator["text"] = str(pos_args[0])
        return {"action": "assert_visible", "locator": locator, "params": {}}
    if method == "assert_not_visible":
        locator = {}
        if "id" in kwargs:
            locator["id"] = str(kwargs["id"])
        elif pos_args:
            locator["text"] = str(pos_args[0])
        return {"action": "assert_not_visible", "locator": locator, "params": {}}

    warnings.append(f"Unsupported m.{method}(...)")
    return None


def _const_value(node: ast.AST) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in {"APP_ID"}:
        return node.id
    return None
