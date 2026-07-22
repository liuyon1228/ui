from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


@dataclass
class UIElement:
    type: str = ""
    name: str = ""
    label: str = ""
    value: str = ""
    visible: bool = False
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "name": self.name,
            "label": self.label,
            "value": self.value,
            "visible": self.visible,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
        }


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


def is_visible_by_name(elements: list[UIElement], name: str) -> bool:
    return any(e.name == name and e.visible for e in elements)


def exists_by_name(elements: list[UIElement], name: str) -> bool:
    return any(e.name == name for e in elements)


def has_visible_text(elements: list[UIElement], text: str) -> bool:
    return any(e.visible and (e.value == text or e.label == text) for e in elements)


_MANIFEST_PATH = Path(__file__).resolve().parents[2] / "lib" / "pages" / "page-manifest.json"


def _load_manifest() -> dict:
    return json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))


def _match_exists_by_name(names: list[str]) -> Callable[[list[UIElement]], bool]:
    return lambda elements, names=tuple(names): any(exists_by_name(elements, name) for name in names)


def _match_visible_by_name(names: list[str]) -> Callable[[list[UIElement]], bool]:
    return lambda elements, names=tuple(names): any(is_visible_by_name(elements, name) for name in names)


def _match_any_by_name(names: list[str]) -> Callable[[list[UIElement]], bool]:
    return lambda elements, names=tuple(names): any(exists_by_name(elements, name) for name in names)


def _match_webview_overlay() -> Callable[[list[UIElement]], bool]:
    def _match(elements: list[UIElement]) -> bool:
        import os

        if os.environ.get("MAESTRO_PLATFORM", "ios") == "android":
            return any(
                e.visible and "WebView" in e.type and e.width >= 300 and e.height >= 400
                for e in elements
            )
        return any(
            e.type == "XCUIElementTypeWebView" and e.visible and e.width >= 390 and e.height >= 800
            for e in elements
        )

    return _match


def _build_matcher(spec: dict) -> Callable[[list[UIElement]], bool]:
    kind = spec.get("kind", "")
    names = list(spec.get("names", []) or [])
    if kind == "existsByName":
        return _match_exists_by_name(names)
    if kind == "visibleByName":
        return _match_visible_by_name(names)
    if kind == "anyByName":
        return _match_any_by_name(names)
    if kind == "webviewOverlay":
        return _match_webview_overlay()
    return lambda _: False


def _build_state(specs: list[dict]) -> Callable[[list[UIElement]], dict]:
    def _get_state(elements: list[UIElement]) -> dict:
        state: dict = {}
        for spec in specs:
            key = spec["key"]
            kind = spec.get("kind", "")
            names = list(spec.get("names", []) or [])
            if kind in ("visibleByName", "existsByName", "anyByName"):
                state[key] = any(
                    is_visible_by_name(elements, name) if kind == "visibleByName" else exists_by_name(elements, name)
                    for name in names
                )
        return state

    return _get_state


def _build_popup_rules(items: list[dict]) -> list[PopupRule]:
    return [
        PopupRule(
            key=item["key"],
            names=list(item.get("names", []) or []),
            texts=list(item.get("texts", []) or []),
        )
        for item in items
    ]


def _build_pages() -> list[PageModule]:
    manifest = _load_manifest()
    pages: list[PageModule] = []
    for item in manifest.get("pages", []):
        pages.append(
            PageModule(
                name=item["name"],
                priority=int(item["priority"]),
                match=_build_matcher(item.get("match", {})),
                get_state=_build_state(list(item.get("state", []) or [])),
                popup_rules=_build_popup_rules(list(item.get("popupRules", []) or [])),
            )
        )
    pages.sort(key=lambda p: p.priority)
    return pages


GLOBAL_POPUP_RULES: list[PopupRule] = _build_popup_rules(
    list(_load_manifest().get("globalPopupRules", []) or [])
)

_all_pages: list[PageModule] = _build_pages()


def register_page(page: PageModule) -> None:
    _all_pages.append(page)
    _all_pages.sort(key=lambda p: p.priority)


def get_pages() -> list[PageModule]:
    return _all_pages
