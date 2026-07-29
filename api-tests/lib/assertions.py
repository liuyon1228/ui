"""常用接口断言。"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from jsonschema import ValidationError, validate

from lib.api_client import APIError, APIResponse
from lib.settings import get_settings


def assert_status(resp: APIResponse, expected: int | Iterable[int]) -> APIResponse:
    expected_set = {expected} if isinstance(expected, int) else set(expected)
    assert resp.status_code in expected_set, (
        f"期望 HTTP {expected_set}，实际 {resp.status_code}；"
        f"{resp.method} {resp.safe_url}；body={resp.text[:500]}"
    )
    return resp


def assert_business_ok(
    resp: APIResponse,
    *,
    ec_field: str | None = None,
    ec_success: int | None = None,
) -> dict[str, Any]:
    """校验业务成功码（默认 ec == 0，字段可从 Settings 覆盖）。"""
    settings = get_settings()
    field = ec_field or settings.ec_field
    success = settings.ec_success if ec_success is None else ec_success
    data = resp.json()
    assert isinstance(data, Mapping), f"响应 JSON 应为对象，实际: {type(data).__name__}"
    assert field in data, f"响应缺少业务码字段 {field!r}: {data}"
    assert data[field] == success, (
        f"业务失败: {field}={data[field]!r}，期望 {success}；"
        f"em={(data.get('em') or data.get('msg') or data.get('message'))!r}；body={data}"
    )
    return dict(data)


def assert_json_schema(resp: APIResponse, schema: Mapping[str, Any]) -> Any:
    data = resp.json()
    try:
        validate(instance=data, schema=schema)
    except ValidationError as exc:
        raise AssertionError(
            f"JSON Schema 校验失败: {exc.message}；path={list(exc.path)}"
        ) from exc
    return data


def assert_has_keys(data: Mapping[str, Any], keys: Iterable[str]) -> None:
    missing = [k for k in keys if k not in data]
    assert not missing, f"响应缺少字段: {missing}；实际 keys={list(data.keys())}"


def extract_token(
    data: Mapping[str, Any],
    paths: Iterable[str] = ("token", "data.token", "data.access_token", "access_token"),
) -> str:
    """按候选路径提取 token。"""
    for path in paths:
        cur: Any = data
        ok = True
        for part in path.split("."):
            if not isinstance(cur, Mapping) or part not in cur:
                ok = False
                break
            cur = cur[part]
        if ok and cur:
            return str(cur)
    raise APIError(f"无法从响应中提取 token，候选路径={list(paths)}；data={data}")
