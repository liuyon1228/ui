from __future__ import annotations
import base64
import io
import logging
from typing import Any

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

_ocr_instance = None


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


MAX_OCR_WIDTH = 750


def ocr_from_screenshot(screenshot_b64: str) -> list[dict[str, Any]]:
    """Decode base64 screenshot → resize → PaddleOCR → return list with original-scale coords."""
    import time
    t0 = time.time()

    img_data = base64.b64decode(screenshot_b64)
    img = Image.open(io.BytesIO(img_data)).convert("RGB")
    orig_w, orig_h = img.size

    scale = 1.0
    if orig_w > MAX_OCR_WIDTH:
        scale = MAX_OCR_WIDTH / orig_w
        new_w = MAX_OCR_WIDTH
        new_h = int(orig_h * scale)
        img = img.resize((new_w, new_h), Image.LANCZOS)
        logger.info("Resized screenshot %dx%d → %dx%d (scale=%.3f)", orig_w, orig_h, new_w, new_h, scale)

    img_np = np.array(img)
    ocr = _get_ocr()
    results = ocr.ocr(img_np)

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

            cx_pct = round(cx_ocr / ocr_w * 100, 1)
            cy_pct = round(cy_ocr / ocr_h * 100, 1)

            items.append({
                "text": text,
                "confidence": round(confidence, 4),
                "center_x": round(cx_ocr / scale) if scale != 1.0 else round(cx_ocr),
                "center_y": round(cy_ocr / scale) if scale != 1.0 else round(cy_ocr),
                "center_x_pct": cx_pct,
                "center_y_pct": cy_pct,
                "img_width": orig_w,
                "img_height": orig_h,
            })

    elapsed = time.time() - t0
    logger.info("OCR completed in %.1fs, found %d items", elapsed, len(items))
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
