"""Platform detection for Case Recorder."""

from __future__ import annotations

import os
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def get_platform() -> str:
    platform = os.environ.get("MAESTRO_PLATFORM", "").strip().lower()
    if platform in ("ios", "android"):
        return platform
    env_file = _PROJECT_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("MAESTRO_PLATFORM="):
                value = line.split("=", 1)[1].strip()
                if value in ("ios", "android"):
                    return value
    return "ios"


def is_android() -> bool:
    return get_platform() == "android"


def is_ios() -> bool:
    return get_platform() == "ios"


def default_app_id() -> str:
    if is_android():
        return os.environ.get("APP_ID") or _read_env("APP_ID_ANDROID", "com.live.soulchill")
    return os.environ.get("APP_ID") or _read_env("APP_ID_IOS", "live.soulchill.ios")


def _read_env(key: str, default: str) -> str:
    env_file = _PROJECT_ROOT / ".env"
    if not env_file.exists():
        return default
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    return default
