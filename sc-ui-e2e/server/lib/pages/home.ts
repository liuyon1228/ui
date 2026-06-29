import { existsByName, isVisibleByName } from "./types";
import type { PageModule, UIElement } from "./types";

const homePage: PageModule = {
  name: "home",
  priority: 60,

  match(elements: UIElement[]): boolean {
    return existsByName(elements, "home_page") || existsByName(elements, "星球");
  },

  getState(elements: UIElement[]) {
    return {
      hasPlanet: isVisibleByName(elements, "home_page") || isVisibleByName(elements, "星球"),
    };
  },

  popupRules: [
    { key: "novice_task", names: ["planet novice task close icon"], texts: [] },
    { key: "popup_close", names: ["popup_close_btn"], texts: [] },
    { key: "game_close", names: ["Planet gameCloseBtn"], texts: [] },
  ],
};

export default homePage;
