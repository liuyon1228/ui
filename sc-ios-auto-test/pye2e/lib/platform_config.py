"""Platform-aware configuration for iOS / Android E2E runs."""

from __future__ import annotations

import os
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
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


def get_platform() -> str:
    platform = os.environ.get("MAESTRO_PLATFORM", "").strip().lower()
    if platform in ("ios", "android"):
        return platform
    platform = _read_env_file("MAESTRO_PLATFORM", "ios").strip().lower()
    return platform if platform in ("ios", "android") else "ios"


def get_app_id() -> str:
    platform = get_platform()
    if os.environ.get("APP_ID"):
        return os.environ["APP_ID"]
    if platform == "android":
        return _read_env_file("APP_ID_ANDROID", "com.live.soulchill")
    return _read_env_file("APP_ID_IOS", "live.soulchill.ios")


def is_ios() -> bool:
    return get_platform() == "ios"


def is_android() -> bool:
    return get_platform() == "android"


APP_ID = get_app_id()
