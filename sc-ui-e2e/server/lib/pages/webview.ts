import type { PageModule, UIElement } from "./types";

const webviewOverlay: PageModule = {
  name: "webview_overlay",
  priority: 10,

  match(elements: UIElement[]): boolean {
    return elements.some(
      (e) =>
        e.type === "XCUIElementTypeWebView" &&
        e.visible &&
        e.width >= 390 &&
        e.height >= 800
    );
  },

  getState() {
    return {};
  },

  popupRules: [
    { key: "h5_popup_close", names: ["h5_popup_close_btn"], texts: [] },
    { key: "game_close", names: ["Planet gameCloseBtn"], texts: [] },
  ],
};

export default webviewOverlay;
