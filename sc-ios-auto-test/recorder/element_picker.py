"""元素反向定位 — 根据点击坐标从 UI 层级中找到最佳匹配元素并推荐定位策略。

工作流程：
    1. 解析 WDA /source XML
    2. 将百分比坐标转换为绝对像素
    3. 找到所有包含该坐标的元素
    4. 选最小面积的可交互元素
    5. 推荐定位策略（id > text > point）
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .platform import is_android

_PROGRAMMATIC_ID_RE = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*(?:[._][a-zA-Z0-9_]+)*$')
_BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


@dataclass
class PickedElement:
    type: str = ""
    name: str = ""
    label: str = ""
    value: str = ""
    visible: bool = False
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0

    @property
    def area(self) -> int:
        return self.width * self.height

    @property
    def center_x(self) -> int:
        return self.x + self.width // 2

    @property
    def center_y(self) -> int:
        return self.y + self.height // 2

    def contains(self, px: int, py: int) -> bool:
        return (self.x <= px <= self.x + self.width and
                self.y <= py <= self.y + self.height)

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "name": self.name,
            "label": self.label,
            "value": self.value,
            "visible": self.visible,
            "x": self.x, "y": self.y,
            "width": self.width, "height": self.height,
            "center_x": self.center_x, "center_y": self.center_y,
        }


@dataclass
class LocatorStrategy:
    type: str        # "id" / "text" / "point"
    value: str
    confidence: str  # "high" / "medium" / "low"
    recommended: bool = False


INTERACTABLE_TYPES = {
    "XCUIElementTypeButton",
    "XCUIElementTypeTextField",
    "XCUIElementTypeSecureTextField",
    "XCUIElementTypeSearchField",
    "XCUIElementTypeSwitch",
    "XCUIElementTypeSlider",
    "XCUIElementTypeLink",
    "XCUIElementTypeCell",
    "XCUIElementTypeImage",
    "XCUIElementTypeStaticText",
    "XCUIElementTypeOther",
}

ANDROID_INTERACTABLE_TYPES = {
    "android.widget.Button",
    "android.widget.ImageButton",
    "android.widget.EditText",
    "android.widget.AutoCompleteTextView",
    "android.widget.CheckBox",
    "android.widget.RadioButton",
    "android.widget.Switch",
    "android.widget.TextView",
    "android.widget.ImageView",
    "android.view.View",
}


def _is_android_xml(xml: str) -> bool:
    stripped = xml.lstrip()
    return stripped.startswith("<hierarchy") or 'resource-id="' in stripped[:500]


def _parse_bounds(bounds: str) -> tuple[int, int, int, int]:
    match = _BOUNDS_RE.match(bounds or "")
    if not match:
        return 0, 0, 0, 0
    x1, y1, x2, y2 = (int(match.group(i)) for i in range(1, 5))
    return x1, y1, max(0, x2 - x1), max(0, y2 - y1)


def _collect_android_elements(node: ET.Element, result: list[PickedElement]) -> None:
    elem_class = node.attrib.get("class", "")
    content_desc = node.attrib.get("content-desc", "")
    resource_id = node.attrib.get("resource-id", "")
    text = node.attrib.get("text", "")
    clickable = node.attrib.get("clickable", "false") == "true"
    if elem_class or content_desc or resource_id or text:
        name = content_desc
        if not name and resource_id:
            name = resource_id.rsplit("/", 1)[-1]
        x, y, width, height = _parse_bounds(node.attrib.get("bounds", ""))
        displayed = node.attrib.get("displayed", "true") != "false"
        is_interactable = (
            elem_class in ANDROID_INTERACTABLE_TYPES
            or clickable
            or bool(content_desc)
        )
        if is_interactable or text:
            result.append(PickedElement(
                type=elem_class,
                name=name,
                label=text,
                value=text,
                visible=displayed,
                x=x,
                y=y,
                width=width,
                height=height,
            ))
    for child in node:
        _collect_android_elements(child, result)


def _safe_int(val: str | None) -> int:
    if not val:
        return 0
    try:
        return int(val)
    except ValueError:
        return 0


def _collect_elements(node: ET.Element, result: list[PickedElement]) -> None:
    elem_type = node.attrib.get("type", "")
    if elem_type:
        result.append(PickedElement(
            type=elem_type,
            name=node.attrib.get("name", ""),
            label=node.attrib.get("label", ""),
            value=node.attrib.get("value", ""),
            visible=node.attrib.get("visible") == "true",
            x=_safe_int(node.attrib.get("x")),
            y=_safe_int(node.attrib.get("y")),
            width=_safe_int(node.attrib.get("width")),
            height=_safe_int(node.attrib.get("height")),
        ))
    for child in node:
        _collect_elements(child, result)


def _is_programmatic_id(name: str) -> bool:
    """判断 name 是否像程序化设置的 accessibilityIdentifier（而非文本内容）。"""
    if not name or " " in name:
        return False
    return bool(_PROGRAMMATIC_ID_RE.match(name))


def _are_overlapping(a: PickedElement, b: PickedElement) -> bool:
    """判断两个元素是否在空间上重叠（父子或包含关系）。"""
    return (a.contains(b.center_x, b.center_y) or
            b.contains(a.center_x, a.center_y))


def _is_name_functionally_unique(
    elements: list[PickedElement], name: str, target: PickedElement,
) -> bool:
    """检查 name 是否「功能性唯一」。

    同名元素如果都和 target 空间重叠（如 Button 内的 StaticText），
    maestro-runner 的 CONTAINS 匹配仍能正确定位，视为有效唯一。
    """
    same_name = [e for e in elements if e.visible and e.name == name]
    if len(same_name) <= 1:
        return True
    return all(_are_overlapping(target, e) for e in same_name)


def _is_label_functionally_unique(
    elements: list[PickedElement], label: str, target: PickedElement,
) -> bool:
    same_label = [
        e for e in elements
        if e.visible and (e.label == label or e.value == label)
    ]
    if len(same_label) <= 1:
        return True
    return all(_are_overlapping(target, e) for e in same_label)


def pick_element_at(
    xml: str,
    click_x_pct: float,
    click_y_pct: float,
    screen_width: int,
    screen_height: int,
) -> dict:
    """根据百分比坐标在 UI 层级中反向定位元素。

    Args:
        xml: WDA /source XML 字符串。
        click_x_pct: 点击 X 坐标百分比 (0-100)。
        click_y_pct: 点击 Y 坐标百分比 (0-100)。
        screen_width: 设备屏幕宽度（逻辑像素）。
        screen_height: 设备屏幕高度（逻辑像素）。

    Returns:
        {
            "found": True,
            "element": {"type": ..., "name": ..., ...},
            "strategies": [{"type": "id", "value": ..., "confidence": ..., "recommended": True}, ...],
            "all_candidates": [...]
        }
    """
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        point_str = f"{click_x_pct:.0f}%,{click_y_pct:.0f}%"
        return {
            "found": False,
            "element": None,
            "error": f"invalid UI hierarchy: {exc}",
            "strategies": [
                {"type": "point", "value": point_str, "confidence": "low", "recommended": True}
            ],
            "all_candidates": [],
        }
    all_elements: list[PickedElement] = []
    android_mode = is_android() or _is_android_xml(xml)
    if android_mode:
        _collect_android_elements(root, all_elements)
        interactable_types = ANDROID_INTERACTABLE_TYPES
        root_types = set()
    else:
        _collect_elements(root, all_elements)
        interactable_types = INTERACTABLE_TYPES
        root_types = {"XCUIElementTypeApplication", "XCUIElementTypeWindow"}

    px = int(click_x_pct / 100.0 * screen_width)
    py = int(click_y_pct / 100.0 * screen_height)

    candidates = [
        e for e in all_elements
        if e.visible and e.contains(px, py) and e.area > 0
    ]

    if not candidates:
        point_str = f"{click_x_pct:.0f}%,{click_y_pct:.0f}%"
        return {
            "found": False,
            "element": None,
            "strategies": [
                {"type": "point", "value": point_str, "confidence": "low", "recommended": True}
            ],
            "all_candidates": [],
        }

    interactable = [e for e in candidates if e.type in interactable_types or (android_mode and e.name)]
    pool = interactable if interactable else candidates
    best = min(pool, key=lambda e: e.area)

    # 如果 best 是大容器（没有 name/label 且面积 > 屏幕 50%），尝试最近邻查找
    if not best.name and not best.label and best.area > screen_width * screen_height * 0.5:
        tolerance = 20  # 像素容差
        nearby_elems = [
            e for e in all_elements
            if e.visible and e.area > 0
            and e.area < screen_width * screen_height * 0.5
            and (e.name or e.label)
            and abs(e.center_x - px) < e.width // 2 + tolerance
            and abs(e.center_y - py) < e.height // 2 + tolerance
        ]
        if nearby_elems:
            nearest = min(nearby_elems, key=lambda e: (
                (e.center_x - px) ** 2 + (e.center_y - py) ** 2
            ))
            best = nearest
            candidates = candidates + [nearest]

    strategies: list[dict] = []
    has_recommended = False

    # 限制回溯范围：面积不超过 best 的 10 倍，排除根节点和全屏容器
    screen_area = screen_width * screen_height
    max_area = max(best.area * 10, 50000)  # 至少允许 50000 px²
    nearby = [
        c for c in candidates
        if c.type not in root_types
        and c.area < min(max_area, screen_area * 0.8)
    ]

    id_source = None
    id_confidence = "high"
    id_index = None  # 非唯一时的匹配序号

    def _count_in_candidates(name: str) -> int:
        return sum(1 for c in candidates if c.visible and c.name == name)

    def _calc_index(elem: PickedElement) -> int:
        """按 XML 文档顺序计算 elem 在全局同名元素中的 index（从 0 开始）。"""
        idx = 0
        for e in all_elements:
            if e.visible and e.name == elem.name:
                if e.x == elem.x and e.y == elem.y and e.width == elem.width and e.height == elem.height:
                    return idx
                idx += 1
        return 0

    # 优先使用点击目标元素自身的 id，避免误选邻近容器
    if best.name and _is_programmatic_id(best.name):
        id_source = best
        id_confidence = "high"
        id_index = None if _is_name_functionally_unique(all_elements, best.name, best) else _calc_index(best)
    elif best.name and _is_name_functionally_unique(all_elements, best.name, best):
        id_source = best
        id_confidence = "high"
        id_index = None

    # 先找程序化 ID（仅当 best 自身没有合适 id 时）
    if not id_source:
        for c in sorted(nearby, key=lambda e: e.area):
            if c.name and _is_programmatic_id(c.name):
                is_globally_unique = _is_name_functionally_unique(all_elements, c.name, c)
                is_position_unique = _count_in_candidates(c.name) == 1

                if is_globally_unique:
                    id_source = c
                    id_confidence = "high"
                    id_index = None
                    break
                elif is_position_unique:
                    id_source = c
                    id_confidence = "high"
                    id_index = _calc_index(c)
                    break

    # 没有程序化 ID → 找唯一的非程序化 name
    if not id_source:
        for c in sorted(nearby, key=lambda e: e.area):
            if c.name and _is_name_functionally_unique(all_elements, c.name, c):
                id_source = c
                id_confidence = "high"
                id_index = None
                break

    # CONTAINS 歧义检查
    if id_source and id_source.name:
        id_val = id_source.name
        has_ambiguity = any(
            e.visible and e.name != id_val and id_val in e.name
            for e in all_elements
        )
        if has_ambiguity:
            id_confidence = "medium"

    # 优先用 best 元素自身的 text，如果没有则从近邻候选中回溯
    text_source = best
    display_text = best.label or best.value
    if not display_text or not _is_label_functionally_unique(all_elements, display_text, best):
        text_source = None
        for c in sorted(nearby, key=lambda e: e.area):
            text_val = c.label or c.value
            if text_val and _is_label_functionally_unique(all_elements, text_val, c):
                text_source = c
                break

    if id_source and id_source.name:
        is_rec = not has_recommended
        id_strategy = {
            "type": "id", "value": id_source.name,
            "confidence": id_confidence, "recommended": is_rec,
        }
        if id_index is not None:
            id_strategy["index"] = id_index
        strategies.append(id_strategy)
        if is_rec:
            has_recommended = True

    if text_source:
        display_text = text_source.label or text_source.value
    else:
        display_text = None
    if display_text and text_source and _is_label_functionally_unique(all_elements, display_text, text_source):
        is_rec = not has_recommended
        strategies.append({
            "type": "text", "value": display_text,
            "confidence": "medium", "recommended": is_rec,
        })
        if is_rec:
            has_recommended = True

    point_str = f"{click_x_pct:.0f}%,{click_y_pct:.0f}%"
    strategies.append({
        "type": "point", "value": point_str,
        "confidence": "low", "recommended": not has_recommended,
    })

    return {
        "found": True,
        "element": best.to_dict(),
        "strategies": strategies,
        "all_candidates": [e.to_dict() for e in candidates[:10]],
    }
