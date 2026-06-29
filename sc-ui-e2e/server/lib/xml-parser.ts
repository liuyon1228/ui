import { XMLParser } from "fast-xml-parser";
import {
  getPages,
  GLOBAL_POPUP_RULES,
  isVisibleByName,
  hasVisibleText,
} from "./pages";
import type { UIElement, PageModule, PopupRule } from "./pages";

export type { UIElement };

export interface PageInfo {
  name: string;
  [key: string]: unknown;
}

export interface PopupsInfo {
  list: string;
  [key: string]: unknown;
}

export interface CheckResult {
  page: PageInfo;
  popups: PopupsInfo;
  srcLen: number;
  elements: UIElement[];
}

const parser = new XMLParser({
  ignoreAttributes: false,
  attributeNamePrefix: "@_",
  allowBooleanAttributes: true,
});

interface XmlNode {
  [key: string]: unknown;
  "@_type"?: string;
  "@_name"?: string;
  "@_label"?: string;
  "@_value"?: string;
  "@_visible"?: string;
  "@_x"?: string;
  "@_y"?: string;
  "@_width"?: string;
  "@_height"?: string;
}

function collectNodes(node: unknown, result: UIElement[]): void {
  if (!node || typeof node !== "object") return;

  const n = node as XmlNode;
  const type = n["@_type"] ?? "";
  const name = String(n["@_name"] ?? "");
  const label = String(n["@_label"] ?? "");
  const value = String(n["@_value"] ?? "");
  const visible = n["@_visible"] === "true";
  const width = parseInt(String(n["@_width"] ?? "0"), 10);
  const height = parseInt(String(n["@_height"] ?? "0"), 10);
  const x = parseInt(String(n["@_x"] ?? "0"), 10);
  const y = parseInt(String(n["@_y"] ?? "0"), 10);

  if (type) {
    result.push({ type, name, label, value, visible, x, y, width, height });
  }

  for (const key of Object.keys(n)) {
    if (key.startsWith("@_")) continue;
    const child = n[key];
    if (Array.isArray(child)) {
      for (const item of child) collectNodes(item, result);
    } else if (typeof child === "object" && child !== null) {
      collectNodes(child, result);
    }
  }
}

function matchPage(elements: UIElement[]): PageModule | null {
  for (const page of getPages()) {
    if (page.match(elements)) return page;
  }
  return null;
}

function checkPopupRule(
  rule: PopupRule,
  elements: UIElement[]
): boolean {
  const nameMatch = rule.names.some((n) => isVisibleByName(elements, n));
  const textMatch = rule.texts.some((t) => hasVisibleText(elements, t));
  return nameMatch || textMatch;
}

function toCamelBool(key: string): string {
  return "has" + key.charAt(0).toUpperCase() + key.slice(1).replace(/_([a-z])/g, (_, c) => c.toUpperCase());
}

export function parseWdaXml(xml: string): CheckResult {
  const parsed = parser.parse(xml);
  const elements: UIElement[] = [];
  collectNodes(parsed, elements);

  const matchedPage = matchPage(elements);
  const pageName = matchedPage?.name ?? "unknown";

  const pageInfo: PageInfo = { name: pageName };

  for (const p of getPages()) {
    const boolKey = "is" + p.name
      .split("_")
      .map((s) => s.charAt(0).toUpperCase() + s.slice(1))
      .join("");
    pageInfo[boolKey] = p.name === pageName;
  }

  if (matchedPage) {
    const state = matchedPage.getState(elements);
    for (const [k, v] of Object.entries(state)) {
      pageInfo[k] = v;
    }
  }

  const popupList: string[] = [];
  const popupsInfo: PopupsInfo = { list: "" };

  const seenKeys = new Set<string>();
  for (const p of getPages()) {
    for (const rule of p.popupRules) {
      if (!seenKeys.has(rule.key)) {
        popupsInfo[toCamelBool(rule.key)] = false;
        seenKeys.add(rule.key);
      }
    }
  }
  for (const rule of GLOBAL_POPUP_RULES) {
    if (!seenKeys.has(rule.key)) {
      popupsInfo[toCamelBool(rule.key)] = false;
      seenKeys.add(rule.key);
    }
  }

  const pageRules = matchedPage?.popupRules ?? [];
  const activeRules = [...pageRules, ...GLOBAL_POPUP_RULES];

  for (const rule of activeRules) {
    const found = checkPopupRule(rule, elements);
    popupsInfo[toCamelBool(rule.key)] = found;
    if (found) popupList.push(rule.key);
  }

  popupsInfo.list = popupList.join(",");

  const visibleElements = elements.filter(
    (e) => e.visible && (e.name || e.label)
  );

  return {
    page: pageInfo,
    popups: popupsInfo,
    srcLen: xml.length,
    elements: visibleElements.map((e) => ({
      type: e.type,
      name: e.name,
      label: e.label,
      value: e.value,
      visible: e.visible,
      x: e.x,
      y: e.y,
      width: e.width,
      height: e.height,
    })),
  };
}
