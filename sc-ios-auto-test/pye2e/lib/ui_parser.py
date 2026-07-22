"""WDA XML 语义解析 — 页面识别 + 弹窗检测。

从 WDA /source 返回的原始 XML 中提取结构化信息：
  - 当前页面（login_page / home / register_info / ...）
  - 活跃弹窗列表
  - 可见元素列表

用法（Python case 内直接调用，不走 HTTP Server）::

    from lib.ui_parser import check_ui

    xml_str = m.source()["value"]  # maestro-runner /source 返回
    result = check_ui(xml_str)
    print(result["page"]["name"])   # e.g. "home"
    print(result["popups"]["list"]) # e.g. "novice_task,popup_close"
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .hierarchy import UIElement, collect_elements
from .platform_config import is_android


@dataclass
class PopupRule:
    key: str
    names: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)


@dataclass
class PageModule:
    name: str
    priority: int
    match: Callable[[list[UIElement]], bool] = lambda _: False
    get_state: Callable[[list[UIElement]], dict] = lambda _: {}
    popup_rules: list[PopupRule] = field(default_factory=list)


# ── 元素匹配工具 ─────────────────────────────────────────────


def is_visible_by_name(elements: list[UIElement], name: str) -> bool:
    return any(e.name == name and e.visible for e in elements)


def exists_by_name(elements: list[UIElement], name: str) -> bool:
    return any(e.name == name for e in elements)


def has_visible_text(elements: list[UIElement], text: str) -> bool:
    return any(e.visible and (e.value == text or e.label == text) for e in elements)


# ── 全局弹窗规则 ─────────────────────────────────────────────


GLOBAL_POPUP_RULES: list[PopupRule] = [
    PopupRule(key="allow", names=["允许"], texts=["允许"]),
    PopupRule(key="deny", names=["不允许"], texts=["不允许"]),
    PopupRule(key="got_it", names=["知道了"], texts=["知道了"]),
    PopupRule(key="confirm", names=["确定"], texts=["确定"]),
    PopupRule(key="close", names=["关闭"], texts=["关闭"]),
]


def _element_to_dict(e: UIElement) -> dict:
    return {
        "type": e.type,
        "name": e.name,
        "label": e.label,
        "value": e.value,
        "visible": e.visible,
        "x": e.x,
        "y": e.y,
        "width": e.width,
        "height": e.height,
    }


def _is_webview_overlay(elements: list[UIElement]) -> bool:
    if is_android():
        return any(
            e.visible and "WebView" in e.type and e.width >= 300 and e.height >= 400
            for e in elements
        )
    return any(
        e.type == "XCUIElementTypeWebView"
        and e.visible
        and e.width >= 390
        and e.height >= 800
        for e in elements
    )


# ── 页面定义（与 server/app/pages/ 保持一致） ────────────────


_ALL_PAGES: list[PageModule] = [
    PageModule(
        name="webview_overlay",
        priority=10,
        match=_is_webview_overlay,
        popup_rules=[
            PopupRule(key="h5_popup_close", names=["h5_popup_close_btn"]),
            PopupRule(key="game_close", names=["Planet gameCloseBtn"]),
        ],
    ),
    PageModule(
        name="login_page",
        priority=20,
        match=lambda els: exists_by_name(els, "login_page"),
        get_state=lambda els: {
            "hasAppleLogin": is_visible_by_name(els, "login_apple_button"),
            "hasPhoneLogin": is_visible_by_name(els, "login_phone_button"),
        },
    ),
    PageModule(
        name="soul_test",
        priority=30,
        match=lambda els: exists_by_name(els, "soul_test_page"),
        get_state=lambda els: {
            "hasChoice": is_visible_by_name(els, "soul_test_choice_0"),
            "hasGoHome": is_visible_by_name(els, "soul_test_go_home"),
        },
    ),
    PageModule(
        name="register_info",
        priority=40,
        match=lambda els: is_visible_by_name(els, "register_info_page"),
        popup_rules=[
            PopupRule(key="skip", names=["跳过"], texts=["跳过"]),
        ],
    ),
    PageModule(
        name="register_finish",
        priority=50,
        match=lambda els: is_visible_by_name(els, "register_finish_page"),
        popup_rules=[
            PopupRule(key="skip", names=["跳过"], texts=["跳过"]),
        ],
    ),
    PageModule(
        name="home",
        priority=60,
        match=lambda els: exists_by_name(els, "home_page") or exists_by_name(els, "星球"),
        get_state=lambda els: {
            "hasPlanet": is_visible_by_name(els, "home_page") or is_visible_by_name(els, "星球"),
        },
        popup_rules=[
            PopupRule(key="novice_task", names=["planet novice task close icon"]),
            PopupRule(key="popup_close", names=["popup_close_btn"]),
            PopupRule(key="game_close", names=["Planet gameCloseBtn"]),
        ],
    ),
    PageModule(
        name="chat_room",
        priority=12,
        match=lambda els: exists_by_name(els, "chat_room_page"),
        popup_rules=[
            PopupRule(key="room_exit", names=["room_exit_dialog"]),
        ],
    ),
    PageModule(
        name="video_room",
        priority=13,
        match=lambda els: exists_by_name(els, "video_room_page"),
        popup_rules=[
            PopupRule(key="room_exit", names=["room_exit_dialog"]),
        ],
    ),
    PageModule(
        name="single_live",
        priority=14,
        match=lambda els: exists_by_name(els, "single_live_page"),
        popup_rules=[
            PopupRule(key="room_exit", names=["room_exit_dialog"]),
        ],
    ),
    PageModule(
        name="live_list",
        priority=55,
        match=lambda els: exists_by_name(els, "live_list_page"),
    ),
    PageModule(
        name="feed",
        priority=56,
        match=lambda els: exists_by_name(els, "feed_page"),
    ),
    PageModule(
        name="message",
        priority=57,
        match=lambda els: exists_by_name(els, "msg_page"),
    ),
    PageModule(
        name="profile",
        priority=58,
        match=lambda els: exists_by_name(els, "profile_page"),
    ),
]


def _check_popup_rule(rule: PopupRule, elements: list[UIElement]) -> bool:
    name_match = any(is_visible_by_name(elements, n) for n in rule.names)
    text_match = any(has_visible_text(elements, t) for t in rule.texts)
    return name_match or text_match


def check_ui(xml: str) -> dict:
    """解析 UI hierarchy XML（iOS WDA / Android UIAutomator），返回页面状态 + 弹窗信息。

    Args:
        xml: maestro-runner /source 或 WDA /source 返回的 XML 字符串。

    Returns:
        {
            "page": {"name": "home", "isHome": True, ...},
            "popups": {"list": "novice_task", "hasNoviceTask": True, ...},
            "srcLen": 12345,
            "elements": [{"type": ..., "name": ..., ...}, ...],
        }
    """
    elements = collect_elements(xml)

    pages = sorted(_ALL_PAGES, key=lambda p: p.priority)

    matched_page = None
    for page in pages:
        if page.match(elements):
            matched_page = page
            break

    page_name = matched_page.name if matched_page else "unknown"

    page_info: dict = {"name": page_name}
    for p in pages:
        parts = p.name.split("_")
        bool_key = "is" + "".join(part.capitalize() for part in parts)
        page_info[bool_key] = (p.name == page_name)

    if matched_page:
        state = matched_page.get_state(elements)
        page_info.update(state)

    popup_list: list[str] = []
    popups_info: dict = {"list": ""}

    seen_keys: set[str] = set()
    for p in pages:
        for rule in p.popup_rules:
            if rule.key not in seen_keys:
                popups_info[_to_camel_bool(rule.key)] = False
                seen_keys.add(rule.key)
    for rule in GLOBAL_POPUP_RULES:
        if rule.key not in seen_keys:
            popups_info[_to_camel_bool(rule.key)] = False
            seen_keys.add(rule.key)

    page_rules = matched_page.popup_rules if matched_page else []
    active_rules = list(page_rules) + list(GLOBAL_POPUP_RULES)

    for rule in active_rules:
        found = _check_popup_rule(rule, elements)
        popups_info[_to_camel_bool(rule.key)] = found
        if found:
            popup_list.append(rule.key)

    popups_info["list"] = ",".join(popup_list)

    visible_elements = [
        e for e in elements
        if e.visible and (e.name or e.label)
    ]

    return {
        "page": page_info,
        "popups": popups_info,
        "srcLen": len(xml),
        "elements": [_element_to_dict(e) for e in visible_elements],
    }


def _to_camel_bool(key: str) -> str:
    parts = key.split("_")
    capitalized = "".join(p.capitalize() for p in parts)
    return f"has{capitalized}"
