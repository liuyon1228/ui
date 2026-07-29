"""用例文件头模板 — 参照 sc-ios-auto-test/pye2e/lib/case_doc.py。"""

from __future__ import annotations

from datetime import date

from lib.case_title import CASE_TITLE_LABEL, format_case_title_display

DEFAULT_CASE_EDITOR = "your_name"
CASE_DOC_FRAMEWORK = "pytest + requests"


def build_api_case_module_header(
    filename: str,
    *,
    description: str,
    case_title: str,
    precondition: str = "已配置 BASE_URL 与测试账号",
    steps: str = "    1. TODO: 补充接口调用步骤",
    expected: str = "TODO: 补充预期结果",
    notes: str = "",
    editor: str = DEFAULT_CASE_EDITOR,
    last_modified: str | None = None,
    version: str = "1.0",
) -> str:
    modified = last_modified or date.today().isoformat()
    title_text = case_title.strip()
    if title_text and not title_text.startswith(CASE_TITLE_LABEL):
        title_text = format_case_title_display(title_text)
    elif not title_text:
        title_text = f"{CASE_TITLE_LABEL}: TODO"

    lines = [
        "# -*- coding: utf-8 -*-",
        "",
        '"""',
        f"@file: {filename}",
        f"@description: {description}",
        f"@framework: {CASE_DOC_FRAMEWORK}",
        f"@editor: {editor}",
        f"@last_modified: {modified}",
        f"@version: {version}",
        "@copyright: Copyright (c) 2026",
        "",
        title_text,
        f"前置条件: {precondition}",
        "测试步骤:",
        steps,
        f"预期结果: {expected}",
    ]
    if notes:
        lines.extend(["备注:", notes])
    lines.append('"""')
    return "\n".join(lines)
