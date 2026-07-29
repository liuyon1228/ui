# -*- coding: utf-8 -*-

"""
@file: test_framework_offline.py
@description: 框架离线自检（本地 HTTPServer，不依赖外部服务）
@framework: pytest + requests
@editor: auto
@last_modified: 2026-07-29
@version: 1.0

用例名称: 框架离线自检
前置条件: 无
测试步骤:
    1. 启动本地 mock HTTP 服务
    2. 校验客户端、断言、脱敏日志
预期结果: 核心能力可用且密码不会出现在请求日志中
"""

from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from lib.api_client import APIClient, APIError
from lib.assertions import (
    assert_business_ok,
    assert_has_keys,
    assert_json_schema,
    assert_status,
    extract_token,
)
from lib.case_title import short_case_title
from lib.data_loader import load_case_data


RECEIVED: dict[str, str] = {}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        return

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/health"):
            self._json(200, {"ec": 0, "data": {"status": "up"}})
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode()
        RECEIVED["content_type"] = self.headers.get("Content-Type", "")
        RECEIVED["body"] = raw
        if self.path == "/form":
            self._json(200, {"ec": 0})
            return
        if self.path == "/api/v1/auth/login":
            payload = json.loads(raw or "{}")
            if payload.get("password") == "ok":
                self._json(200, {"ec": 0, "data": {"token": "tok_abc123"}})
            else:
                self._json(200, {"ec": 1001, "em": "bad password"})
            return
        self.send_response(404)
        self.end_headers()

    def _json(self, code: int, body: dict) -> None:
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture(scope="module")
def mock_base_url():
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.mark.smoke
@pytest.mark.order(0)
def test_case_title_and_yaml_helpers():
    """
    用例名称: 框架-用例元数据与 YAML 加载
    预期结果: 标题解析与 data/auth.yaml 可读
    """
    assert short_case_title("用例名称: 框架离线自检\n前置条件: 无") == "框架离线自检"
    data = load_case_data("auth")
    assert "schemas" in data


@pytest.mark.smoke
@pytest.mark.order(0)
def test_client_assert_and_log_redaction(mock_base_url, caplog):
    """
    用例名称: 框架-客户端断言与日志脱敏
    测试步骤:
        1. GET /health 业务成功
        2. POST 登录并校验 token
        3. 确认 password 不出现在日志
    预期结果: 断言通过且日志已脱敏
    """
    client = APIClient(base_url=mock_base_url, timeout=3, retries=0)
    with caplog.at_level(logging.INFO, logger="lib.api_client"):
        health = client.get("/health")
        assert_status(health, 200)
        body = assert_business_ok(health)
        assert_has_keys(body, ["ec", "data"])

        bad = client.post(
            "/api/v1/auth/login",
            json={"phone": "1", "password": "secret-pass-xyz"},
        )
        assert bad.json()["ec"] != 0

        ok = client.post(
            "/api/v1/auth/login",
            json={"phone": "1", "password": "ok"},
        )
        schema = load_case_data("auth")["schemas"]["login_success"]
        assert_json_schema(ok, schema)
        token = extract_token(assert_business_ok(ok))
        assert token == "tok_abc123"

    joined = "\n".join(caplog.messages)
    assert "secret-pass-xyz" not in joined
    assert "password" in joined and "***" in joined
    client.close()


@pytest.mark.smoke
@pytest.mark.order(0)
def test_url_query_secret_redacted(mock_base_url, caplog):
    """
    用例名称: 框架-URL 查询参数脱敏
    预期结果: params 与 URL 内联的 token 都不出现在日志
    """
    client = APIClient(base_url=mock_base_url, timeout=3, retries=0)
    with caplog.at_level(logging.INFO, logger="lib.api_client"):
        client.get("/health", params={"token": "SEC_PARAM_TOK"})
        client.get("/health?token=SEC_URL_TOK")

    joined = "\n".join(caplog.messages)
    assert "SEC_PARAM_TOK" not in joined
    assert "SEC_URL_TOK" not in joined
    client.close()


@pytest.mark.smoke
@pytest.mark.order(0)
def test_form_post_content_type(mock_base_url):
    """
    用例名称: 框架-表单请求 Content-Type 正确
    预期结果: data= 表单不被误标为 application/json
    """
    client = APIClient(base_url=mock_base_url, timeout=3, retries=0)
    client.post("/form", data={"a": "1", "b": "2"})
    assert RECEIVED["content_type"].startswith("application/x-www-form-urlencoded")
    assert RECEIVED["body"] == "a=1&b=2"
    client.close()


@pytest.mark.smoke
@pytest.mark.order(0)
def test_json_post_content_type(mock_base_url):
    """
    用例名称: 框架-JSON 请求 Content-Type 正确
    预期结果: json= 请求自动带 application/json
    """
    client = APIClient(base_url=mock_base_url, timeout=3, retries=0)
    client.post("/form", json={"a": 1})
    assert RECEIVED["content_type"].startswith("application/json")
    client.close()


@pytest.mark.smoke
@pytest.mark.order(0)
def test_connection_error_raises(mock_base_url):
    """
    用例名称: 框架-连接失败抛 APIError
    预期结果: 无效端口请求抛出 APIError
    """
    client = APIClient(base_url="http://127.0.0.1:1", timeout=1, retries=0)
    with pytest.raises(APIError):
        client.get("/x")
    client.close()
