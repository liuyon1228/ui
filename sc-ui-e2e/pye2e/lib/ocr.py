"""PaddleOCR 截图文字识别 — 从 WDA 截图中定位文字坐标。

接受 PNG 原始字节或 base64 字符串，优先使用原始字节（避免编解码开销）。

用法（Python case 内通过 Maestro SDK 调用）::

    # 查找指定文字的坐标（SDK 内部自动截图）
    result = m.ocr_find("登录")
    if result["found"]:
        m.tap(point=result["point"])  # e.g. "50%,90%"

    # 获取所有识别文字
    items = m.ocr_all()
"""

from __future__ import annotations

import base64
import io
import logging
import time
from typing import Any

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

_ocr_instance = None

MAX_OCR_WIDTH = 750


def _get_ocr():
    global _ocr_instance
    if _ocr_instance is None:
        from paddleocr import PaddleOCR
        _ocr_instance = PaddleOCR(
            lang="ch",
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
        )
    return _ocr_instance


def warmup_ocr():
    """Pre-load OCR model and run a dummy inference to warm up."""
    ocr = _get_ocr()
    dummy = np.zeros((100, 300, 3), dtype=np.uint8)
    dummy[:] = 255
    try:
        list(ocr.predict(dummy))
    except Exception:
        pass
    logger.info("OCR warmup done")


def ocr_from_screenshot(
    screenshot: str | bytes,
    region: tuple[float, float, float, float] | None = None,
) -> list[dict[str, Any]]:
    """Decode screenshot -> optional crop -> resize -> PaddleOCR -> return list.

    Args:
        screenshot: PNG image as raw bytes or base64-encoded string.
        region: Optional (top%, left%, bottom%, right%) percentages to crop before OCR.
                e.g. (70, 0, 100, 100) means only scan the bottom 30% of the image.
                Returned coordinates are still in full-image percentage space.
    """
    t0 = time.time()

    img_data = screenshot if isinstance(screenshot, bytes) else base64.b64decode(screenshot)
    img = Image.open(io.BytesIO(img_data)).convert("RGB")
    orig_w, orig_h = img.size

    # Region crop: convert percentage bounds to pixels
    crop_y_offset = 0
    crop_x_offset = 0
    if region:
        top_pct, left_pct, bottom_pct, right_pct = region
        crop_x0 = int(orig_w * left_pct / 100)
        crop_y0 = int(orig_h * top_pct / 100)
        crop_x1 = int(orig_w * right_pct / 100)
        crop_y1 = int(orig_h * bottom_pct / 100)
        img = img.crop((crop_x0, crop_y0, crop_x1, crop_y1))
        crop_x_offset = crop_x0
        crop_y_offset = crop_y0
        logger.info("Cropped region (%d%%,%d%%,%d%%,%d%%) -> %dx%d",
                     top_pct, left_pct, bottom_pct, right_pct, img.size[0], img.size[1])

    cropped_w, cropped_h = img.size

    scale = 1.0
    if cropped_w > MAX_OCR_WIDTH:
        scale = MAX_OCR_WIDTH / cropped_w
        new_w = MAX_OCR_WIDTH
        new_h = int(cropped_h * scale)
        img = img.resize((new_w, new_h), Image.LANCZOS)
        logger.info("Resized %dx%d -> %dx%d (scale=%.3f)",
                     cropped_w, cropped_h, new_w, new_h, scale)

    img_np = np.array(img)
    ocr = _get_ocr()
    results = list(ocr.predict(img_np))

    items: list[dict[str, Any]] = []
    ocr_w, ocr_h = img.size

    for ocr_result in results:
        texts = ocr_result["rec_texts"]
        scores = ocr_result["rec_scores"]
        polys = ocr_result["dt_polys"]

        for i, text in enumerate(texts):
            confidence = float(scores[i]) if i < len(scores) else 0.0
            poly = polys[i] if i < len(polys) else None

            if poly is not None:
                poly_arr = np.array(poly, dtype=float)
                cx_ocr = float((poly_arr[:, 0].min() + poly_arr[:, 0].max()) / 2)
                cy_ocr = float((poly_arr[:, 1].min() + poly_arr[:, 1].max()) / 2)
            else:
                cx_ocr, cy_ocr = 0.0, 0.0

            # Map back to original full-image coordinates
            cx_orig = cx_ocr / scale + crop_x_offset
            cy_orig = cy_ocr / scale + crop_y_offset
            cx_pct = round(cx_orig / orig_w * 100, 1)
            cy_pct = round(cy_orig / orig_h * 100, 1)

            items.append({
                "text": text,
                "confidence": round(confidence, 4),
                "center_x": round(cx_orig),
                "center_y": round(cy_orig),
                "center_x_pct": cx_pct,
                "center_y_pct": cy_pct,
                "img_width": orig_w,
                "img_height": orig_h,
            })

    elapsed = time.time() - t0
    logger.info("OCR completed in %.1fs, found %d items (region=%s)", elapsed, len(items), region)
    return items


def _make_position(item: dict) -> dict:
    x_pct = round(item["center_x_pct"])
    y_pct = round(item["center_y_pct"])
    return {
        "found": True,
        "text": item["text"],
        "point": f"{x_pct}%,{y_pct}%",
        "center_x": item["center_x"],
        "center_y": item["center_y"],
        "center_x_pct": item["center_x_pct"],
        "center_y_pct": item["center_y_pct"],
        "confidence": item["confidence"],
    }


def find_text_position(items: list[dict], target_text: str) -> dict:
    """Find OCR item matching target_text. Prefers exact match over substring match."""
    exact = [it for it in items if it["text"] == target_text]
    if exact:
        return _make_position(exact[0])

    contains = [it for it in items if target_text in it["text"]]
    if contains:
        best = min(contains, key=lambda it: len(it["text"]))
        return _make_position(best)

    return {"found": False, "text": target_text, "point": ""}


def ocr_all(
    screenshot: str | bytes,
    region: tuple[float, float, float, float] | None = None,
) -> list[dict[str, Any]]:
    """对截图做 OCR，返回所有识别到的文字列表。

    Args:
        screenshot: PNG image as raw bytes or base64-encoded string.
        region: Optional (top%, left%, bottom%, right%) to crop before OCR.
    """
    return ocr_from_screenshot(screenshot, region=region)


def ocr_find(
    screenshot: str | bytes,
    target_text: str,
    region: tuple[float, float, float, float] | None = None,
) -> dict:
    """对截图做 OCR 并查找指定文字，返回坐标信息。

    Args:
        screenshot: PNG image as raw bytes or base64-encoded string.
        target_text: 要查找的文字。
        region: Optional (top%, left%, bottom%, right%) to crop before OCR.
                e.g. (70, 0, 100, 100) = only scan bottom 30%.
                Coordinates in the result are still in full-image space.

    Returns:
        {
            "found": True/False,
            "text": "登录",
            "point": "50%,90%",      # 可直接用于 m.tap(point=...)
            "center_x": 207,
            "center_y": 1173,
            "center_x_pct": 49.7,
            "center_y_pct": 89.6,
            "confidence": 0.9876,
        }
    """
    items = ocr_from_screenshot(screenshot, region=region)
    return find_text_position(items, target_text)
