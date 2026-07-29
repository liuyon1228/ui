# -*- coding: utf-8 -*-

"""
@file: test_settings_env.py
@description: .env 解析规则自检（引号、行内注释、export 前缀）
@framework: pytest + requests
@editor: auto
@last_modified: 2026-07-29
@version: 1.0

用例名称: 框架-.env 解析
前置条件: 无
测试步骤:
    1. 构造含引号 / 行内注释 / export 的 .env 片段
    2. 校验解析结果
预期结果: 值不含引号与注释残留
"""

from __future__ import annotations

import pytest

from lib.settings import _parse_env_line


@pytest.mark.smoke
@pytest.mark.order(0)
@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ('BASE_URL="https://a.example.com"', ("BASE_URL", "https://a.example.com")),
        ("TEST_PASSWORD='p@ss word'", ("TEST_PASSWORD", "p@ss word")),
        ("REQUEST_TIMEOUT=15  # 行内注释", ("REQUEST_TIMEOUT", "15")),
        ("export TEST_ENV=staging", ("TEST_ENV", "staging")),
        ('EC_FIELD="ec#1"', ("EC_FIELD", "ec#1")),
        ("# 整行注释", None),
        ("", None),
        ("NO_EQUALS_SIGN", None),
    ],
)
def test_parse_env_line(line: str, expected: tuple[str, str] | None):
    """
    用例名称: 框架-.env 单行解析
    预期结果: 引号被剥离、行内注释被去除、非法行返回 None
    """
    assert _parse_env_line(line) == expected
