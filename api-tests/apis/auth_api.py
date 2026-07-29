"""认证相关接口封装。

路径为示例占位，接入真实服务时按文档替换。
"""

from __future__ import annotations

from typing import Any

from lib.api_client import APIClient, APIResponse


class AuthAPI:
    """登录 / 登出 / 当前用户。"""

    LOGIN_PATH = "/api/v1/auth/login"
    LOGOUT_PATH = "/api/v1/auth/logout"
    PROFILE_PATH = "/api/v1/user/profile"
    HEALTH_PATH = "/health"

    def __init__(self, client: APIClient):
        self.client = client

    def health(self) -> APIResponse:
        return self.client.get(self.HEALTH_PATH)

    def login(self, phone: str, password: str, **extra: Any) -> APIResponse:
        payload = {"phone": phone, "password": password, **extra}
        return self.client.post(self.LOGIN_PATH, json=payload)

    def logout(self) -> APIResponse:
        return self.client.post(self.LOGOUT_PATH)

    def profile(self) -> APIResponse:
        return self.client.get(self.PROFILE_PATH)
