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


def _parse_env_line(line: str) -> tuple[str, str] | None:
    """解析一行 .env，返回 (key, value)；注释/空行返回 None。

    支持 `export KEY=value`、引号包裹的值、以及未加引号时的行内注释。
    """
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    if line.startswith("export "):
        line = line[len("export ") :]
    key, value = line.split("=", 1)
    key = key.strip()
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        # 引号内的 # 属于值本身，直接去掉外层引号
        value = value[1:-1]
    elif "#" in value:
        value = value.split("#", 1)[0].strip()
    return (key, value) if key else None


def _read_env_file(key: str, default: str = "") -> str:
    if not _ENV_FILE.exists():
        return default
    for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
        parsed = _parse_env_line(line)
        if parsed and parsed[0] == key:
            return parsed[1]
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
        parsed = _parse_env_line(line)
        if not parsed:
            continue
        key, value = parsed
        os.environ.setdefault(key, value)
        loaded[key] = value
    return loaded
