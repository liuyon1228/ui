from . import PageModule, PopupRule, UIElement, is_visible_by_name

register_info = PageModule(
    name="register_info",
    priority=40,
    match=lambda els: is_visible_by_name(els, "register_info_page"),
    get_state=lambda _: {},
    popup_rules=[
        PopupRule(key="skip", names=["跳过"], texts=["跳过"]),
    ],
)

register_finish = PageModule(
    name="register_finish",
    priority=50,
    match=lambda els: is_visible_by_name(els, "register_finish_page"),
    get_state=lambda _: {},
    popup_rules=[
        PopupRule(key="skip", names=["跳过"], texts=["跳过"]),
    ],
)
