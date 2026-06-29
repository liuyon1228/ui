import { existsByName, isVisibleByName } from "./types";
import type { PageModule, UIElement } from "./types";

const loginPage: PageModule = {
  name: "login_page",
  priority: 20,

  match(elements: UIElement[]): boolean {
    return existsByName(elements, "login_page");
  },

  getState(elements: UIElement[]) {
    return {
      hasAppleLogin: isVisibleByName(elements, "login_apple_button"),
      hasPhoneLogin: isVisibleByName(elements, "login_phone_button"),
    };
  },

  popupRules: [],
};

export default loginPage;
