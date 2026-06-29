import { isVisibleByName } from "./types";
import type { PageModule, UIElement } from "./types";

const registerInfo: PageModule = {
  name: "register_info",
  priority: 40,

  match(elements: UIElement[]): boolean {
    return isVisibleByName(elements, "register_info_page");
  },

  getState() {
    return {};
  },

  popupRules: [
    { key: "skip", names: ["跳过"], texts: ["跳过"] },
  ],
};

const registerFinish: PageModule = {
  name: "register_finish",
  priority: 50,

  match(elements: UIElement[]): boolean {
    return isVisibleByName(elements, "register_finish_page");
  },

  getState() {
    return {};
  },

  popupRules: [
    { key: "skip", names: ["跳过"], texts: ["跳过"] },
  ],
};

export { registerInfo, registerFinish };
