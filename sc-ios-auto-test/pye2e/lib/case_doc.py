"""录制用例文件头模板 — Python / YAML 共用。"""

from __future__ import annotations

from datetime import date

from lib.case_title import CASE_TITLE_LABEL, format_case_title_display

DEFAULT_CASE_EDITOR = "your_name"
CASE_DOC_FRAMEWORK_PY = "pytest + maestro-runner + WDA"
CASE_DOC_FRAMEWORK_YAML = "maestro-runner YAML Flow"
CASE_DOC_PLATFORM_PY_DEFAULT = (
    "双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）"
)
CASE_DOC_PLATFORM_PY_IOS = "iOS（@pytest.mark.ios_only）"
CASE_DOC_PLATFORM_YAML_DEFAULT = (
    "双平台通用（平台专用: tags 加 ios_only 或 android_only）"
)
CASE_DOC_PLATFORM_YAML_IOS = "iOS（tags: ios_only）"


def build_pycase_module_header(
    filename: str,
    *,
    description: str,
    case_title: str,
    precondition: str = "用户已登录应用",
    steps: str = "    1. TODO: 根据录制步骤补充",
    expected: str = "TODO: 补充预期结果",
    notes: str = "",
    editor: str = DEFAULT_CASE_EDITOR,
    platform: str = CASE_DOC_PLATFORM_PY_DEFAULT,
    last_modified: str | None = None,
    version: str = "1.0",
) -> str:
    """生成 pytest 用例模块头（编码声明 + docstring 元数据）。"""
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
        f"@framework: {CASE_DOC_FRAMEWORK_PY}",
        f"@platform: {platform}",
        f"@recorded_by: {editor}",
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


def build_yaml_case_comments(
    filename: str,
    *,
    description: str,
    case_title: str,
    editor: str = DEFAULT_CASE_EDITOR,
    platform: str = CASE_DOC_PLATFORM_YAML_DEFAULT,
    last_modified: str | None = None,
    version: str = "1.0",
    precondition: str = "用户已登录应用",
    expected: str = "TODO: 补充预期结果",
) -> str:
    """生成 YAML flow 步骤前的注释元数据块。"""
    modified = last_modified or date.today().isoformat()
    title_text = case_title.strip()
    if title_text and not title_text.startswith(CASE_TITLE_LABEL):
        title_text = format_case_title_display(title_text)
    elif not title_text:
        title_text = f"{CASE_TITLE_LABEL}: TODO"

    lines = [
        f"# @file: {filename}",
        f"# @description: {description}",
        f"# @framework: {CASE_DOC_FRAMEWORK_YAML}",
        f"# @platform: {platform}",
        f"# @recorded_by: {editor}",
        f"# @editor: {editor}",
        f"# @last_modified: {modified}",
        f"# @version: {version}",
        "# @copyright: Copyright (c) 2026",
        "#",
        f"# {title_text}",
        f"# 前置条件: {precondition}",
        f"# 预期结果: {expected}",
    ]
    return "\n".join(lines)
