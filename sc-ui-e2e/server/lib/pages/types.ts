export interface UIElement {
  type: string;
  name: string;
  label: string;
  value: string;
  visible: boolean;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface PopupRule {
  key: string;
  names: string[];
  texts: string[];
}

export interface PageModule {
  name: string;
  priority: number;
  match(elements: UIElement[]): boolean;
  getState(elements: UIElement[]): Record<string, unknown>;
  popupRules: PopupRule[];
}

export function isVisibleByName(elements: UIElement[], name: string): boolean {
  return elements.some((e) => e.name === name && e.visible);
}

export function existsByName(elements: UIElement[], name: string): boolean {
  return elements.some((e) => e.name === name);
}

export function hasVisibleText(elements: UIElement[], text: string): boolean {
  return elements.some(
    (e) => e.visible && (e.value === text || e.label === text)
  );
}
