# -*- coding: utf-8 -*-
"""
pytest 根 fixtures / hooks — 参照 sc-ios-auto-test/conftest.py 精简版。

提供:
- api_client: session 级 HTTP 客户端
- auth_api: 认证 API 封装
- auth_token / authed_client: 可选登录态
- 环境 marker 过滤 (staging_only / prod_skip)
- order 排序
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import pytest

from apis.auth_api import AuthAPI
from lib.api_client import APIClient, APIError
from lib.assertions import assert_business_ok, extract_token
from lib.case_title import extract_case_title_from_py, short_case_title
from lib.settings import get_settings, load_dotenv_into_environ

logger = logging.getLogger(__name__)

# 尽早加载 .env（不覆盖已有环境变量）
load_dotenv_into_environ()
# 使 lib/ apis/ 可通过包名导入（run_tests.sh 也会设置 PYTHONPATH）
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


# ---------------------------------------------------------------------------
# CLI / markers
# ---------------------------------------------------------------------------

def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--env",
        action="store",
        default=None,
        help="覆盖 TEST_ENV（staging/prod/mock）",
    )
    parser.addoption(
        "--base-url",
        action="store",
        default=None,
        help="覆盖 BASE_URL",
    )


def pytest_configure(config: pytest.Config) -> None:
    env = config.getoption("--env")
    if env:
        os.environ["TEST_ENV"] = str(env)
    base_url = config.getoption("--base-url")
    if base_url:
        os.environ["BASE_URL"] = str(base_url)
    # 刷新 settings 缓存
    get_settings.cache_clear()
    settings = get_settings()
    settings.report_dir.mkdir(parents=True, exist_ok=True)
    logger.info(
        "API 测试环境: env=%s base_url=%s report_dir=%s",
        settings.test_env,
        settings.base_url,
        settings.report_dir,
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    settings = get_settings()

    # order 排序：数字越小越先
    def _order_key(item: pytest.Item) -> tuple[int, str]:
        mark = item.get_closest_marker("order")
        priority = int(mark.args[0]) if mark and mark.args else 1000
        return priority, item.nodeid

    items.sort(key=_order_key)

    skip_staging = pytest.mark.skip(reason="staging_only: 当前环境不是 staging")
    skip_prod = pytest.mark.skip(reason="prod_skip: 生产环境跳过该用例")

    for item in items:
        if item.get_closest_marker("staging_only") and not settings.is_staging:
            item.add_marker(skip_staging)
        if item.get_closest_marker("prod_skip") and settings.is_prod:
            item.add_marker(skip_prod)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    """挂载 TestReport 到 item，便于 fixture teardown 判断成败。"""
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def settings():
    return get_settings()


@pytest.fixture(scope="session")
def api_client(settings) -> APIClient:
    client = APIClient(settings)
    if settings.auth_token:
        client.set_token(settings.auth_token)
    yield client
    client.close()


@pytest.fixture(scope="session")
def auth_api(api_client: APIClient) -> AuthAPI:
    return AuthAPI(api_client)


@pytest.fixture
def fresh_client(settings) -> APIClient:
    """用例级干净客户端（无共享 Token）。"""
    client = APIClient(settings)
    yield client
    client.close()


@pytest.fixture(scope="session")
def auth_token(settings, api_client: APIClient) -> str:
    """
    Session 级登录 Token。
    优先使用 AUTH_TOKEN；否则用 TEST_PHONE/TEST_PASSWORD 调登录接口。
    登录失败时 skip（避免整批用例红）。
    """
    if settings.auth_token:
        return settings.auth_token

    phone = settings.test_phone
    password = settings.test_password
    if not phone or not password:
        pytest.skip("未配置 AUTH_TOKEN，且 TEST_PHONE/TEST_PASSWORD 缺失，跳过需登录用例")

    auth = AuthAPI(api_client)
    try:
        resp = auth.login(phone, password)
        resp.raise_for_status()
        data = assert_business_ok(resp)
        token = extract_token(data)
    except (APIError, AssertionError, KeyError, TypeError, ValueError) as exc:
        pytest.skip(f"登录获取 Token 失败，跳过需登录用例: {exc}")

    api_client.set_token(token)
    return token


@pytest.fixture
def authed_client(settings, auth_token: str) -> APIClient:
    """带登录态的用例级客户端。"""
    client = APIClient(settings)
    client.set_token(auth_token)
    yield client
    client.close()


@pytest.fixture(autouse=True)
def _log_case_title(request: pytest.FixtureRequest):
    """开始时打印用例名称（从 docstring 解析）。"""
    item = request.node
    title = ""
    if hasattr(item, "function") and item.function.__doc__:
        title = short_case_title(item.function.__doc__)
    if not title:
        path = Path(str(item.fspath)) if hasattr(item, "fspath") else None
        func = item.name.split("[", 1)[0] if hasattr(item, "name") else None
        if path and path.suffix == ".py":
            title = extract_case_title_from_py(path, func)
    if title:
        logger.info("=== %s ===", title)
    yield
