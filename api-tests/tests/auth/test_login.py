# -*- coding: utf-8 -*-

"""
@file: test_login.py
@description: 登录接口示例用例（路径/字段为占位，接入真实服务时替换）
@framework: pytest + requests
@editor: auto
@last_modified: 2026-07-29
@version: 1.0
@copyright: Copyright (c) 2026

用例名称: 登录接口示例
前置条件: 已配置 BASE_URL；正向用例需 TEST_PHONE/TEST_PASSWORD
测试步骤:
    1. 调用登录接口
    2. 校验 HTTP / 业务码 / Schema
预期结果: 正向登录成功返回 token；负向登录返回业务失败
"""

from __future__ import annotations

import logging

import pytest
import requests

from apis.auth_api import AuthAPI
from lib.api_client import APIClient, APIError
from lib.assertions import assert_business_ok, assert_json_schema, assert_status, extract_token
from lib.data_loader import load_case_data
from lib.settings import Settings

logger = logging.getLogger(__name__)


@pytest.mark.auth
@pytest.mark.smoke
@pytest.mark.order(10)
@pytest.mark.prod_skip
def test_login_success(settings: Settings, fresh_client: APIClient):
    """
    用例名称: 登录-合法账号成功
    前置条件: TEST_PHONE / TEST_PASSWORD 已配置
    测试步骤:
        1. POST /api/v1/auth/login
        2. 校验业务成功码并提取 token
    预期结果: 返回 token
    """
    if not settings.test_phone or not settings.test_password:
        pytest.skip("TEST_PHONE / TEST_PASSWORD 未配置")

    auth = AuthAPI(fresh_client)
    try:
        resp = auth.login(settings.test_phone, settings.test_password)
    except APIError as exc:
        if isinstance(exc.cause, (requests.ConnectionError, requests.Timeout)):
            pytest.skip(f"无法连接 BASE_URL: {exc.cause}")
        raise

    if resp.status_code == 404:
        pytest.skip("登录路径未接入真实服务（404），请修改 AuthAPI.LOGIN_PATH")

    assert_status(resp, range(200, 300))
    data = load_case_data("auth")
    schema = data.get("schemas", {}).get("login_success")
    if schema:
        assert_json_schema(resp, schema)

    body = assert_business_ok(resp)
    token = extract_token(body)
    assert token, "登录成功但 token 为空"
    logger.info("login success, token_prefix=%s...", token[:8])


@pytest.mark.auth
@pytest.mark.negative
@pytest.mark.order(11)
@pytest.mark.prod_skip
def test_login_invalid_password(settings: Settings, fresh_client: APIClient):
    """
    用例名称: 登录-错误密码失败
    前置条件: BASE_URL 可访问
    测试步骤:
        1. 使用错误密码调用登录接口
    预期结果: 业务码非成功，或 HTTP 4xx
    """
    data = load_case_data("auth")
    invalid = data.get("login", {}).get("invalid", {})
    phone = invalid.get("phone") or settings.test_phone or "0000000000"
    password = invalid.get("password") or "wrong-password"

    auth = AuthAPI(fresh_client)
    try:
        resp = auth.login(phone, password)
    except APIError as exc:
        if isinstance(exc.cause, (requests.ConnectionError, requests.Timeout)):
            pytest.skip(f"无法连接 BASE_URL: {exc.cause}")
        raise

    if resp.status_code == 404:
        pytest.skip("登录路径未接入真实服务（404），请修改 AuthAPI.LOGIN_PATH")

    # 允许 HTTP 4xx，或 HTTP 200 但业务码失败
    if 400 <= resp.status_code < 500:
        logger.info("login rejected by HTTP %s", resp.status_code)
        return

    assert_status(resp, range(200, 300))
    body = resp.json()
    ec_field = settings.ec_field
    assert ec_field in body, f"响应缺少 {ec_field}: {body}"
    assert body[ec_field] != settings.ec_success, (
        f"错误密码不应业务成功: {body}"
    )
