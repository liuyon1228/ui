"""Parse iOS (WDA) and Android (UIAutomator) UI hierarchy XML into UIElement list."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass


@dataclass
class UIElement:
    type: str = ""
    name: str = ""
    label: str = ""
    value: str = ""
    visible: bool = False
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0


_BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


def _safe_int(val: str | None) -> int:
    if not val:
        return 0
    try:
        return int(val)
    except ValueError:
        return 0


def _parse_bounds(bounds: str) -> tuple[int, int, int, int]:
    match = _BOUNDS_RE.match(bounds or "")
    if not match:
        return 0, 0, 0, 0
    x1, y1, x2, y2 = (int(match.group(i)) for i in range(1, 5))
    return x1, y1, max(0, x2 - x1), max(0, y2 - y1)


def _collect_ios_nodes(node: ET.Element, result: list[UIElement]) -> None:
    elem_type = node.attrib.get("type", "")
    if elem_type:
        result.append(UIElement(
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
        _collect_ios_nodes(child, result)


def _collect_android_nodes(node: ET.Element, result: list[UIElement]) -> None:
    elem_class = node.attrib.get("class", "")
    if elem_class or node.attrib.get("resource-id") or node.attrib.get("content-desc"):
        content_desc = node.attrib.get("content-desc", "")
        resource_id = node.attrib.get("resource-id", "")
        text = node.attrib.get("text", "")
        name = content_desc
        if not name and resource_id:
            name = resource_id.rsplit("/", 1)[-1]
        x, y, width, height = _parse_bounds(node.attrib.get("bounds", ""))
        displayed = node.attrib.get("displayed", "true")
        result.append(UIElement(
            type=elem_class,
            name=name,
            label=text,
            value=text,
            visible=displayed != "false",
            x=x,
            y=y,
            width=width,
            height=height,
        ))
    for child in node:
        _collect_android_nodes(child, result)


def is_android_xml(xml: str) -> bool:
    stripped = xml.lstrip()
    return stripped.startswith("<hierarchy") or 'resource-id="' in stripped[:500]


def collect_elements(xml: str) -> list[UIElement]:
    root = ET.fromstring(xml)
    elements: list[UIElement] = []
    if is_android_xml(xml):
        _collect_android_nodes(root, elements)
    else:
        _collect_ios_nodes(root, elements)
    return elements
