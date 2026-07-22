"""平台用例过滤 — ios_only / android_only / 通用（双平台）。"""

from __future__ import annotations

import os

from .platform_config import get_platform

IOS_ONLY = "ios_only"
ANDROID_ONLY = "android_only"


def current_platform() -> str:
    return get_platform()


def case_platform_tags(tags: list[str] | None) -> set[str]:
    if not tags:
        return set()
    return {t for t in tags if t in (IOS_ONLY, ANDROID_ONLY)}


def should_skip_platform(tags: list[str] | None, platform: str | None = None) -> str | None:
    """若用例不应在当前平台运行，返回 skip 原因；否则返回 None。"""
    platform = platform or current_platform()
    ptags = case_platform_tags(tags)
    if IOS_ONLY in ptags and platform == "android":
        return "ios_only: skipped on Android"
    if ANDROID_ONLY in ptags and platform == "ios":
        return "android_only: skipped on iOS"
    return None


def is_cross_platform(tags: list[str] | None) -> bool:
    return not case_platform_tags(tags)
