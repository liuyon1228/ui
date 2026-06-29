from __future__ import annotations
import re
import xml.etree.ElementTree as ET

from .pages import (
    UIElement,
    PopupRule,
    get_pages,
    GLOBAL_POPUP_RULES,
    is_visible_by_name,
    has_visible_text,
)


def _safe_int(val: str | None) -> int:
    if not val:
        return 0
    try:
        return int(val)
    except ValueError:
        return 0


def _collect_nodes(node: ET.Element, result: list[UIElement]) -> None:
    elem_type = node.attrib.get("type", "")
    if elem_type:
        result.append(UIElement(
            type=elem_type,
            name=node.attrib.get("name", ""),
            label=node.attrib.get("label", ""),
            value=node.attrib.get("value", ""),
            visible=node.attrib.get("visible") == "true",
            x=_safe_int(node.attrib.get("x")),
            y=_safe_int(node.attrib.get("y")),
            width=_safe_int(node.attrib.get("width")),
            height=_safe_int(node.attrib.get("height")),
        ))
    for child in node:
        _collect_nodes(child, result)


def _to_camel_bool(key: str) -> str:
    parts = key.split("_")
    capitalized = "".join(p.capitalize() for p in parts)
    return f"has{capitalized}"


def _check_popup_rule(rule: PopupRule, elements: list[UIElement]) -> bool:
    name_match = any(is_visible_by_name(elements, n) for n in rule.names)
    text_match = any(has_visible_text(elements, t) for t in rule.texts)
    return name_match or text_match


def parse_wda_xml(xml: str) -> dict:
    root = ET.fromstring(xml)

    elements: list[UIElement] = []
    _collect_nodes(root, elements)

    pages = get_pages()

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
        "elements": [e.to_dict() for e in visible_elements],
    }
