"""配置管理 — 参照 sc-ios-auto-test/pye2e/lib/platform_config.py。

优先级: os.environ > .env 文件 > 默认值
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_ENV_FILE = _PROJECT_ROOT / ".env"


def _read_env_file(key: str, default: str = "") -> str:
    if not _ENV_FILE.exists():
        return default
    for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if k.strip() == key:
                return v.strip()
    return default


def _env(key: str, default: str = "") -> str:
    value = os.environ.get(key)
    if value is not None and str(value).strip() != "":
        return str(value).strip()
    return _read_env_file(key, default)


def _env_int(key: str, default: int) -> int:
    raw = _env(key, str(default))
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"环境变量 {key}={raw!r} 不是合法整数") from exc


@dataclass(frozen=True)
class Settings:
    """运行时配置快照。"""

    test_env: str
    base_url: str
    request_timeout: int
    request_retries: int
    ec_field: str
    ec_success: int
    test_phone: str
    test_password: str
    auth_token: str
    report_dir: Path
    project_root: Path

    @property
    def is_staging(self) -> bool:
        return self.test_env == "staging"

    @property
    def is_prod(self) -> bool:
        return self.test_env in ("prod", "production")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    report_raw = _env("REPORT_DIR", "")
    report_dir = (
        Path(report_raw)
        if report_raw
        else _PROJECT_ROOT / "reports"
    )
    if not report_dir.is_absolute():
        report_dir = _PROJECT_ROOT / report_dir

    return Settings(
        test_env=_env("TEST_ENV", "staging").lower(),
        base_url=_env("BASE_URL", "https://api-staging.example.com").rstrip("/"),
        request_timeout=_env_int("REQUEST_TIMEOUT", 30),
        request_retries=_env_int("REQUEST_RETRIES", 2),
        ec_field=_env("EC_FIELD", "ec"),
        ec_success=_env_int("EC_SUCCESS", 0),
        test_phone=_env("TEST_PHONE", ""),
        test_password=_env("TEST_PASSWORD", ""),
        auth_token=_env("AUTH_TOKEN", ""),
        report_dir=report_dir,
        project_root=_PROJECT_ROOT,
    )


def load_dotenv_into_environ() -> dict[str, str]:
    """将 .env 写入 os.environ（不覆盖已有环境变量）。"""
    loaded: dict[str, str] = {}
    if not _ENV_FILE.exists():
        return loaded
    for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key:
            os.environ.setdefault(key, value)
            loaded[key] = value
    return loaded
