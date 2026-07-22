"""用例名称解析 — 录制导出与 HTML 报告共用。

报告展示约定（参照 Allure）：
- 标题区只显示短名称「用例名称」
- 「测试步骤 / 预期结果」属于说明/明细，不拼进标题
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

CASE_TITLE_LABEL = "用例名称"
CASE_EDITOR_LABEL = "编辑人"
_DEFAULT_PY_DOC = "录制生成的测试用例。"

# 标题提取时遇到这些字段即停止（不属于用例短名称）
_TITLE_STOP_PREFIXES = (
    "测试步骤",
    "预期结果",
    "前置条件",
    "备注",
    "@",
    "编辑人",
    "Recorded by",
)


def format_case_title_display(raw: str) -> str:
    """将用户输入格式化为报告/注释用的「用例名称: …」展示文本（仅短名称）。"""
    text = short_case_title(raw)
    if not text:
        return ""
    if text.startswith(CASE_TITLE_LABEL):
        return text
    return f"{CASE_TITLE_LABEL}: {text}"


def short_case_title(raw: str) -> str:
    """从 docstring / 元数据中提取短用例名称（不含测试步骤、预期结果）。"""
    text = inspect.cleandoc(raw or "").strip()
    if not text:
        return ""

    # 优先找「用例名称:」行
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        for prefix in (f"{CASE_TITLE_LABEL}:", f"{CASE_TITLE_LABEL}："):
            if line.startswith(prefix):
                return line[len(prefix) :].strip()
        # 若全文以「用例名称」开头但该行无冒号后续内容，继续下一行

    # 兼容误拼：整段以「用例名称: xxx 测试步骤: …」写在一行
    head = text.splitlines()[0].strip()
    for prefix in (f"{CASE_TITLE_LABEL}:", f"{CASE_TITLE_LABEL}："):
        if head.startswith(prefix):
            head = head[len(prefix) :].strip()
            break
    for stop in _TITLE_STOP_PREFIXES:
        idx = head.find(stop)
        if idx > 0:
            head = head[:idx].strip(" ：:，,")
            break
    # 非结构化短文：取第一行，遇停用前缀截断
    if head and not any(head.startswith(s) for s in _TITLE_STOP_PREFIXES):
        if head != _DEFAULT_PY_DOC and not head.startswith("Recorded by Case Recorder"):
            return head
    return ""


def parse_case_title_from_doc(doc: str) -> str:
    """从 Python docstring 提取报告展示用例名称（仅短名称）。"""
    name = short_case_title(doc)
    if not name:
        return ""
    return format_case_title_display(name)


def extract_case_title_from_yaml(path: Path) -> str:
    """从 YAML flow 步骤前注释提取用例名称（仅短名称）。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    body = text.split("---", 1)[1] if "---" in text else text
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped.startswith("#"):
            if stripped.startswith("-"):
                break
            continue
        content = stripped[1:].strip()
        if content.startswith(f"{CASE_TITLE_LABEL}:") or content.startswith(
            f"{CASE_TITLE_LABEL}："
        ):
            return format_case_title_display(short_case_title(content))
        if any(content.startswith(s) for s in _TITLE_STOP_PREFIXES):
            continue
    return ""


def extract_case_title_from_py(path: Path, func_name: str | None = None) -> str:
    """从 Python 测试文件提取用例名称。"""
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
        title = parse_case_title_from_doc(mod_doc)
        if title:
            return title
    return ""


def resolve_case_title_from_nodeid(project_root: Path, nodeid: str) -> str:
    """根据 pytest nodeid 从磁盘上的用例文件解析用例名称。"""
    file_part = nodeid.split("::", 1)[0]
    func_part = nodeid.split("::", 1)[1].split("[", 1)[0] if "::" in nodeid else None
    path = Path(file_part)
    if not path.is_absolute():
        path = project_root / path
    if not path.is_file():
        return ""

    if path.suffix == ".yaml":
        return extract_case_title_from_yaml(path)
    if path.suffix == ".py":
        return extract_case_title_from_py(path, func_part)
    return ""
