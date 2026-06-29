import { existsByName, isVisibleByName } from "./types";
import type { PageModule, UIElement } from "./types";

const soulTest: PageModule = {
  name: "soul_test",
  priority: 30,

  match(elements: UIElement[]): boolean {
    return existsByName(elements, "soul_test_page");
  },

  getState(elements: UIElement[]) {
    return {
      hasChoice: isVisibleByName(elements, "soul_test_choice_0"),
      hasGoHome: isVisibleByName(elements, "soul_test_go_home"),
    };
  },

  popupRules: [],
};

export default soulTest;
