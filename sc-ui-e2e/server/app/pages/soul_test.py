from . import PageModule, UIElement, exists_by_name, is_visible_by_name

soul_test = PageModule(
    name="soul_test",
    priority=30,
    match=lambda els: exists_by_name(els, "soul_test_page"),
    get_state=lambda els: {
        "hasChoice": is_visible_by_name(els, "soul_test_choice_0"),
        "hasGoHome": is_visible_by_name(els, "soul_test_go_home"),
    },
    popup_rules=[],
)
