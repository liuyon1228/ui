from __future__ import annotations
from dataclasses import dataclass, field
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


GLOBAL_POPUP_RULES: list[PopupRule] = [
    PopupRule(key="allow", names=["允许"], texts=["允许"]),
    PopupRule(key="deny", names=["不允许"], texts=["不允许"]),
    PopupRule(key="got_it", names=["知道了"], texts=["知道了"]),
    PopupRule(key="confirm", names=["确定"], texts=["确定"]),
    PopupRule(key="close", names=["关闭"], texts=["关闭"]),
]

_all_pages: list[PageModule] = []


def register_page(page: PageModule) -> None:
    _all_pages.append(page)
    _all_pages.sort(key=lambda p: p.priority)


def get_pages() -> list[PageModule]:
    return _all_pages


def _init_pages() -> None:
    from .login import login_page
    from .home import home_page
    from .webview import webview_overlay
    from .soul_test import soul_test
    from .register import register_info, register_finish

    for p in [webview_overlay, login_page, soul_test, register_info, register_finish, home_page]:
        register_page(p)


_init_pages()
