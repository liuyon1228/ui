"""OpenCV 模板匹配 — 在截图中查找图形化按钮/图标。

用于 OCR 无法识别的纯图形元素（如圆形 × 关闭按钮）。

核心策略: 截图(3x)和模板(@2x)都归一化到 1x 后匹配，
大幅缩小搜索区域（面积 ÷9），单次匹配 ~5ms。
"""

import logging
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

# 缓存: key=模板名, value=归一化到 1x 的灰度模板
_tmpl_cache_1x: dict[str, np.ndarray] = {}


def _get_asset_scale(template_name: str) -> int:
    """从文件名解析资源倍率: @2x→2, @3x→3, 无标注→1。"""
    if "@3x" in template_name:
        return 3
    if "@2x" in template_name:
        return 2
    return 1


def _load_template_1x(template_name: str) -> np.ndarray | None:
    """加载模板并归一化到 1x 灰度图（带缓存）。"""
    if template_name in _tmpl_cache_1x:
        return _tmpl_cache_1x[template_name]

    tmpl_path = _TEMPLATES_DIR / template_name
    if not tmpl_path.exists():
        logger.error("Template not found: %s", tmpl_path)
        return None

    tmpl = cv2.imread(str(tmpl_path), cv2.IMREAD_GRAYSCALE)
    if tmpl is None:
        logger.error("Failed to load template: %s", tmpl_path)
        return None

    asset_scale = _get_asset_scale(template_name)
    if asset_scale > 1:
        h, w = tmpl.shape[:2]
        tmpl = cv2.resize(tmpl, (w // asset_scale, h // asset_scale))

    _tmpl_cache_1x[template_name] = tmpl
    return tmpl


def find_template(
    screenshot: bytes,
    template_name: str,
    threshold: float = 0.87,
    screen_scale: int = 3,
) -> dict:
    """在截图中查找模板图片，返回中心坐标（百分比）。

    策略: 截图和模板都归一化到 1x 后做灰度匹配，坐标换算回原始百分比。

    Args:
        screenshot: PNG 格式的截图 bytes。
        template_name: 模板文件名（在 pye2e/templates/ 目录下）。
        threshold: 匹配阈值 (0-1)，越高越严格。
        screen_scale: 截图设备的屏幕倍率（iPhone 通常为 3）。

    Returns:
        {"found": True, "point": "86.3%,33.5%", "confidence": 0.93, ...}
        或 {"found": False, "confidence": <best_conf>}
    """
    img_arr = np.frombuffer(screenshot, np.uint8)
    img = cv2.imdecode(img_arr, cv2.IMREAD_GRAYSCALE)
    if img is None:
        return {"found": False, "confidence": 0.0}

    tmpl = _load_template_1x(template_name)
    if tmpl is None:
        return {"found": False, "confidence": 0.0}

    img_h, img_w = img.shape[:2]

    # 截图归一化到 1x
    if screen_scale > 1:
        img = cv2.resize(img, (img_w // screen_scale, img_h // screen_scale))

    search_h, search_w = img.shape[:2]
    tmpl_h, tmpl_w = tmpl.shape[:2]

    if tmpl_h > search_h or tmpl_w > search_w:
        return {"found": False, "confidence": 0.0}

    result = cv2.matchTemplate(img, tmpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)

    if max_val >= threshold:
        # 坐标换算回百分比（基于 1x 图尺寸，等价于原始百分比）
        cx_1x = max_loc[0] + tmpl_w // 2
        cy_1x = max_loc[1] + tmpl_h // 2
        cx_pct = cx_1x / search_w * 100
        cy_pct = cy_1x / search_h * 100
        point = f"{cx_pct:.1f}%,{cy_pct:.1f}%"
        logger.info("Template '%s' found at %s (conf=%.3f)", template_name, point, max_val)
        return {
            "found": True,
            "point": point,
            "confidence": max_val,
            "center_x_pct": cx_pct,
            "center_y_pct": cy_pct,
        }

    logger.debug("Template '%s' not found (best=%.3f < %.3f)", template_name, max_val, threshold)
    return {"found": False, "confidence": max_val}
