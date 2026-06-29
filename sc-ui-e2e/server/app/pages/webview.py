from . import PageModule, PopupRule, UIElement

webview_overlay = PageModule(
    name="webview_overlay",
    priority=10,
    match=lambda els: any(
        e.type == "XCUIElementTypeWebView" and e.visible and e.width >= 390 and e.height >= 800
        for e in els
    ),
    get_state=lambda _: {},
    popup_rules=[
        PopupRule(key="h5_popup_close", names=["h5_popup_close_btn"]),
        PopupRule(key="game_close", names=["Planet gameCloseBtn"]),
    ],
)
