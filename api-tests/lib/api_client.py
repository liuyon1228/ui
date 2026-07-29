"""HTTP 客户端 — 参照 sc-ios-auto-test Maestro Session + 重试模式。"""

from __future__ import annotations

import logging
import time
from typing import Any, Mapping
from urllib.parse import urljoin

import requests
from requests import Response, Session
from requests.adapters import HTTPAdapter

from lib.settings import Settings, get_settings

logger = logging.getLogger(__name__)

# 请求/响应日志脱敏字段（小写比对）
_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "passwd",
        "pwd",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "secret",
        "sms_code",
        "verify_code",
    }
)


class APIError(Exception):
    """接口请求失败（网络 / HTTP / 业务层均可抛出）。"""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        response: "APIResponse | None" = None,
        cause: BaseException | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.response = response
        self.cause = cause


class APIResponse:
    """对 requests.Response 的薄封装，便于断言与日志。"""

    def __init__(self, response: Response, elapsed_ms: float):
        self._response = response
        self.elapsed_ms = elapsed_ms
        self.status_code = response.status_code
        self.headers = response.headers
        self.url = response.url
        self.method = response.request.method if response.request else ""
        self._json: Any | None = None
        self._json_parsed = False

    @property
    def text(self) -> str:
        return self._response.text

    @property
    def content(self) -> bytes:
        return self._response.content

    @property
    def ok(self) -> bool:
        return self._response.ok

    def json(self) -> Any:
        if not self._json_parsed:
            try:
                self._json = self._response.json()
            except ValueError as exc:
                raise APIError(
                    f"响应不是合法 JSON: {self.method} {self.url}",
                    status_code=self.status_code,
                    response=self,
                    cause=exc,
                ) from exc
            self._json_parsed = True
        return self._json

    def raise_for_status(self) -> "APIResponse":
        try:
            self._response.raise_for_status()
        except requests.HTTPError as exc:
            raise APIError(
                f"HTTP {self.status_code}: {self.method} {self.url}",
                status_code=self.status_code,
                response=self,
                cause=exc,
            ) from exc
        return self


class APIClient:
    """基于 requests.Session 的接口客户端。"""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        base_url: str | None = None,
        timeout: int | None = None,
        retries: int | None = None,
        default_headers: Mapping[str, str] | None = None,
    ):
        self.settings = settings or get_settings()
        self.base_url = (base_url or self.settings.base_url).rstrip("/")
        self.timeout = timeout if timeout is not None else self.settings.request_timeout
        self.retries = retries if retries is not None else self.settings.request_retries
        self._session = Session()
        # 关闭 urllib3 自动重试，由本客户端统一控制幂等重试
        adapter = HTTPAdapter(max_retries=0)
        self._session.mount("http://", adapter)
        self._session.mount("https://", adapter)
        self._session.headers.update(
            {
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "ScUi-API-Tests/1.0",
            }
        )
        if default_headers:
            self._session.headers.update(default_headers)

    def set_token(self, token: str, *, header: str = "Authorization", scheme: str = "Bearer") -> None:
        if not token:
            self._session.headers.pop(header, None)
            return
        value = f"{scheme} {token}".strip() if scheme else token
        self._session.headers[header] = value

    def clear_token(self, header: str = "Authorization") -> None:
        self._session.headers.pop(header, None)

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "APIClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        data: Any = None,
        headers: Mapping[str, str] | None = None,
        timeout: int | None = None,
        retries: int | None = None,
        allow_redirects: bool = True,
    ) -> APIResponse:
        url = path if path.startswith("http://") or path.startswith("https://") else urljoin(
            self.base_url + "/", path.lstrip("/")
        )
        method_upper = method.upper()
        # 仅对幂等请求默认重试
        idempotent = method_upper in ("GET", "HEAD", "OPTIONS")
        max_attempts = (retries if retries is not None else self.retries) + 1
        if not idempotent:
            max_attempts = 1

        last_error: BaseException | None = None
        for attempt in range(max_attempts):
            started = time.perf_counter()
            try:
                logger.info(
                    "[REQ] %s %s params=%s json=%s (attempt %s/%s)",
                    method_upper,
                    url,
                    _safe_preview(params),
                    _safe_preview(json),
                    attempt + 1,
                    max_attempts,
                )
                raw = self._session.request(
                    method_upper,
                    url,
                    params=params,
                    json=json,
                    data=data,
                    headers=headers,
                    timeout=timeout or self.timeout,
                    allow_redirects=allow_redirects,
                )
                elapsed_ms = (time.perf_counter() - started) * 1000
                resp = APIResponse(raw, elapsed_ms=elapsed_ms)
                logger.info(
                    "[RESP] %s %s status=%s elapsed=%.0fms body=%s",
                    method_upper,
                    url,
                    resp.status_code,
                    resp.elapsed_ms,
                    _safe_preview(_preview_body(resp)),
                )
                return resp
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_error = exc
                logger.warning(
                    "[REQ-FAIL] %s %s attempt=%s error=%s",
                    method_upper,
                    url,
                    attempt + 1,
                    exc,
                )
                if attempt >= max_attempts - 1:
                    break
                time.sleep(min(2 ** attempt, 5))

        raise APIError(
            f"请求失败: {method_upper} {url}",
            cause=last_error,
        )

    def get(self, path: str, **kwargs: Any) -> APIResponse:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> APIResponse:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> APIResponse:
        return self.request("PUT", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> APIResponse:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> APIResponse:
        return self.request("DELETE", path, **kwargs)


def _preview_body(resp: APIResponse) -> Any:
    """优先按 JSON 解析后再脱敏；解析失败则回退原文。"""
    try:
        return resp.json()
    except APIError:
        return resp.text


def _redact(value: Any) -> Any:
    """递归脱敏 mapping 中的敏感字段，避免日志泄露口令/Token。"""
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if str(key).lower() in _SENSITIVE_KEYS:
                out[str(key)] = "***"
            else:
                out[str(key)] = _redact(item)
        return out
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _safe_preview(value: Any, limit: int = 500) -> str:
    if value is None:
        return ""
    text = str(_redact(value) if isinstance(value, (Mapping, list)) else value)
    text = text.replace("\n", " ")
    if len(text) > limit:
        return text[:limit] + "..."
    return text
