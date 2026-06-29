from . import PageModule, PopupRule, UIElement, exists_by_name, is_visible_by_name

home_page = PageModule(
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
)
