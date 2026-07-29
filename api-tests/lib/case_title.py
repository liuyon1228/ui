"""用例名称解析 — 参照 sc-ios-auto-test/pye2e/lib/case_title.py。"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

CASE_TITLE_LABEL = "用例名称"
_TITLE_STOP_PREFIXES = (
    "测试步骤",
    "预期结果",
    "前置条件",
    "备注",
    "@",
    "编辑人",
)


def short_case_title(raw: str) -> str:
    text = inspect.cleandoc(raw or "").strip()
    if not text:
        return ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        for prefix in (f"{CASE_TITLE_LABEL}:", f"{CASE_TITLE_LABEL}："):
            if line.startswith(prefix):
                return line[len(prefix) :].strip()
    head = text.splitlines()[0].strip()
    for stop in _TITLE_STOP_PREFIXES:
        idx = head.find(stop)
        if idx > 0:
            head = head[:idx].strip(" ：:，,")
            break
    if head and not any(head.startswith(s) for s in _TITLE_STOP_PREFIXES):
        return head
    return ""


def format_case_title_display(raw: str) -> str:
    text = short_case_title(raw)
    if not text:
        return ""
    if text.startswith(CASE_TITLE_LABEL):
        return text
    return f"{CASE_TITLE_LABEL}: {text}"


def parse_case_title_from_doc(doc: str) -> str:
    name = short_case_title(doc)
    return format_case_title_display(name) if name else ""


def extract_case_title_from_py(path: Path, func_name: str | None = None) -> str:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except (OSError, SyntaxError):
        return ""

    if func_name:
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == func_name:
                doc = ast.get_docstring(node)
                if doc:
                    title = parse_case_title_from_doc(doc)
                    if title:
                        return title

    mod_doc = ast.get_docstring(tree)
    if mod_doc:
        return parse_case_title_from_doc(mod_doc)
    return ""
