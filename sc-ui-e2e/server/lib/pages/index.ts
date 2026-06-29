import type { PageModule, PopupRule } from "./types";
import webviewOverlay from "./webview";
import loginPage from "./login";
import soulTest from "./soul-test";
import { registerInfo, registerFinish } from "./register";
import homePage from "./home";

export type { UIElement, PageModule, PopupRule } from "./types";
export { isVisibleByName, existsByName, hasVisibleText } from "./types";

const allPages: PageModule[] = [
  webviewOverlay,
  loginPage,
  soulTest,
  registerInfo,
  registerFinish,
  homePage,
];

allPages.sort((a, b) => a.priority - b.priority);

export const GLOBAL_POPUP_RULES: PopupRule[] = [
  { key: "allow", names: ["允许"], texts: ["允许"] },
  { key: "deny", names: ["不允许"], texts: ["不允许"] },
  { key: "got_it", names: ["知道了"], texts: ["知道了"] },
  { key: "confirm", names: ["确定"], texts: ["确定"] },
  { key: "close", names: ["关闭"], texts: ["关闭"] },
];

export function getPages(): readonly PageModule[] {
  return allPages;
}

/**
 * 注册新页面模块（支持运行时扩展）
 */
export function registerPage(page: PageModule): void {
  allPages.push(page);
  allPages.sort((a, b) => a.priority - b.priority);
}
