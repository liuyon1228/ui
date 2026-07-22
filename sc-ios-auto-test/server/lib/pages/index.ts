import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import type { PageModule, PopupRule, UIElement } from "./types";

export type { UIElement, PageModule, PopupRule } from "./types";
export { isVisibleByName, existsByName, hasVisibleText } from "./types";

type MatchSpec =
  | { kind: "existsByName" | "visibleByName" | "anyByName"; names: string[] }
  | { kind: "webviewOverlay" };

interface StateSpec {
  key: string;
  kind: "existsByName" | "visibleByName" | "anyByName";
  names: string[];
}

interface PageManifest {
  globalPopupRules: PopupRule[];
  pages: Array<{
    name: string;
    priority: number;
    match: MatchSpec;
    state?: StateSpec[];
    popupRules?: PopupRule[];
  }>;
}

const manifestPath = fileURLToPath(new URL("./page-manifest.json", import.meta.url));
const manifest = JSON.parse(readFileSync(manifestPath, "utf8")) as PageManifest;

function matchExistsByName(names: string[]) {
  return (elements: UIElement[]) => names.some((name) => elements.some((e) => e.name === name));
}

function matchVisibleByName(names: string[]) {
  return (elements: UIElement[]) => names.some((name) => elements.some((e) => e.name === name && e.visible));
}

function matchAnyByName(names: string[]) {
  return (elements: UIElement[]) => names.some((name) => elements.some((e) => e.name === name));
}

function matchWebviewOverlay() {
  return (elements: UIElement[]) =>
    elements.some((e) => {
      if (process.env.MAESTRO_PLATFORM === "android") {
        return e.visible && e.type.includes("WebView") && e.width >= 300 && e.height >= 400;
      }
      return e.type === "XCUIElementTypeWebView" && e.visible && e.width >= 390 && e.height >= 800;
    });
}

function buildMatch(spec: MatchSpec): (elements: UIElement[]) => boolean {
  switch (spec.kind) {
    case "existsByName":
      return matchExistsByName(spec.names);
    case "visibleByName":
      return matchVisibleByName(spec.names);
    case "anyByName":
      return matchAnyByName(spec.names);
    case "webviewOverlay":
      return matchWebviewOverlay();
  }
  return () => false;
}

function buildState(specs: StateSpec[] = []) {
  return (elements: UIElement[]) => {
    const state: Record<string, unknown> = {};
    for (const spec of specs) {
      switch (spec.kind) {
        case "existsByName":
          state[spec.key] = spec.names.some((name) => elements.some((e) => e.name === name));
          break;
        case "visibleByName":
          state[spec.key] = spec.names.some((name) => elements.some((e) => e.name === name && e.visible));
          break;
        case "anyByName":
          state[spec.key] = spec.names.some((name) => elements.some((e) => e.name === name));
          break;
      }
    }
    return state;
  };
}

function clonePopupRules(rules: PopupRule[] = []): PopupRule[] {
  return rules.map((rule) => ({
    key: rule.key,
    names: [...rule.names],
    texts: [...rule.texts],
  }));
}

const allPages: PageModule[] = manifest.pages.map((page) => ({
  name: page.name,
  priority: page.priority,
  match: buildMatch(page.match),
  getState: buildState(page.state),
  popupRules: clonePopupRules(page.popupRules),
}));

allPages.sort((a, b) => a.priority - b.priority);

export const GLOBAL_POPUP_RULES: PopupRule[] = clonePopupRules(manifest.globalPopupRules);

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
