from __future__ import annotations

from .hierarchy import collect_elements
from .pages import (
    UIElement,
    PopupRule,
    get_pages,
    GLOBAL_POPUP_RULES,
    is_visible_by_name,
    has_visible_text,
)


def _to_camel_bool(key: str) -> str:
    parts = key.split("_")
    capitalized = "".join(p.capitalize() for p in parts)
    return f"has{capitalized}"


def _check_popup_rule(rule: PopupRule, elements: list[UIElement]) -> bool:
    name_match = any(is_visible_by_name(elements, n) for n in rule.names)
    text_match = any(has_visible_text(elements, t) for t in rule.texts)
    return name_match or text_match


def _hierarchy_to_page_elements(raw_elements) -> list[UIElement]:
    return [
        UIElement(
            type=e.type,
            name=e.name,
            label=e.label,
            value=e.value,
            visible=e.visible,
            x=e.x,
            y=e.y,
            width=e.width,
            height=e.height,
        )
        for e in raw_elements
    ]


def parse_wda_xml(xml: str) -> dict:
    elements = _hierarchy_to_page_elements(collect_elements(xml))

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
