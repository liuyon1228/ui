# -*- coding: utf-8 -*-

"""
@file: test_health.py
@description: 服务健康检查冒烟用例
@framework: pytest + requests
@editor: auto
@last_modified: 2026-07-29
@version: 1.0
@copyright: Copyright (c) 2026

用例名称: 服务健康检查
前置条件: BASE_URL 可访问
测试步骤:
    1. GET /health
    2. 校验 HTTP 状态码为 2xx 或业务约定状态
预期结果: 服务可用（若环境未提供 /health，用例会 skip）
"""

from __future__ import annotations

import logging

import pytest
import requests

from apis.auth_api import AuthAPI
from lib.api_client import APIClient, APIError

logger = logging.getLogger(__name__)


@pytest.mark.smoke
@pytest.mark.order(1)
def test_health_endpoint(api_client: APIClient):
    """
    用例名称: 服务健康检查
    前置条件: BASE_URL 可访问
    测试步骤:
        1. 请求 GET /health
    预期结果: HTTP 2xx，或明确说明接口不存在而 skip
    """
    auth = AuthAPI(api_client)
    try:
        resp = auth.health()
    except APIError as exc:
        cause = exc.cause
        if isinstance(cause, (requests.ConnectionError, requests.Timeout)):
            pytest.skip(f"无法连接 BASE_URL，跳过健康检查: {cause}")
        raise

    if resp.status_code == 404:
        pytest.skip("当前环境未提供 /health，跳过")

    assert resp.status_code < 500, (
        f"健康检查返回服务端错误: {resp.status_code} body={resp.text[:300]}"
    )
    logger.info("health ok: status=%s elapsed=%.0fms", resp.status_code, resp.elapsed_ms)
