from . import PageModule, UIElement, exists_by_name, is_visible_by_name

login_page = PageModule(
    name="login_page",
    priority=20,
    match=lambda els: exists_by_name(els, "login_page"),
    get_state=lambda els: {
        "hasAppleLogin": is_visible_by_name(els, "login_apple_button"),
        "hasPhoneLogin": is_visible_by_name(els, "login_phone_button"),
    },
    popup_rules=[],
)
