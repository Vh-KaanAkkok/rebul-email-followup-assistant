"""PaddleOCR tabanlı lazy-load OCR katmanı — Trupt_kopya'dan devralındı (UC-08)."""
from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from typing import Any

from src.core.config import settings

logger = logging.getLogger(__name__)

_OCR_ENGINE: Any | None = None


@dataclass(slots=True)
class OcrResult:
    text: str
    page_count: int = 0
    avg_confidence: float | None = None


def is_ocr_available() -> bool:
    try:
        import paddleocr  # noqa: F401
        import paddle  # noqa: F401
        return True
    except Exception:
        return False


def get_ocr_engine():
    global _OCR_ENGINE
    if _OCR_ENGINE is not None:
        return _OCR_ENGINE

    from paddleocr import PaddleOCR  # type: ignore

    requested = (settings.OCR_LANG or "tr").strip().lower()
    langs = [lang for lang in dict.fromkeys((requested, "latin", "en")) if lang]
    last_exc: Exception | None = None
    for lang in langs:
        try:
            kwargs = {
                "use_angle_cls": True,
                "lang": lang,
                "use_gpu": bool(settings.OCR_USE_GPU),
                "show_log": False,
            }
            try:
                _OCR_ENGINE = PaddleOCR(**kwargs)
            except TypeError:
                kwargs.pop("show_log", None)
                _OCR_ENGINE = PaddleOCR(**kwargs)
            return _OCR_ENGINE
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning("PaddleOCR lang=%s baslatilamadi: %s", lang, exc)
    raise RuntimeError(f"PaddleOCR baslatilamadi: {last_exc}")


def _parse_paddle_result(raw: Any) -> tuple[list[str], list[float]]:
    texts: list[str] = []
    scores: list[float] = []

    def walk(node: Any) -> None:
        if node is None:
            return
        if isinstance(node, tuple) and len(node) >= 2 and isinstance(node[0], str):
            t = node[0].strip()
            if t:
                texts.append(t)
            try:
                scores.append(float(node[1]))
            except Exception:
                pass
            return
        if isinstance(node, list):
            if len(node) >= 2 and isinstance(node[1], tuple) and len(node[1]) >= 2:
                walk(node[1])
                return
            for item in node:
                walk(item)
            return
        if isinstance(node, dict):
            for key in ("rec_texts", "texts"):
                for v in node.get(key) or []:
                    if isinstance(v, str) and v.strip():
                        texts.append(v.strip())
            for key in ("rec_scores", "scores"):
                for v in node.get(key) or []:
                    try:
                        scores.append(float(v))
                    except Exception:
                        pass

    walk(raw)
    return texts, scores


def ocr_image_bytes(content: bytes) -> OcrResult:
    if not settings.OCR_ENABLED or not is_ocr_available():
        return OcrResult(text="", page_count=0)
    from PIL import Image  # type: ignore
    import numpy as np  # type: ignore

    image = Image.open(io.BytesIO(content)).convert("RGB")
    raw = get_ocr_engine().ocr(np.array(image), cls=True)
    texts, scores = _parse_paddle_result(raw)
    avg = (sum(scores) / len(scores)) if scores else None
    return OcrResult(text="\n".join(texts).strip(), page_count=1, avg_confidence=avg)


def ocr_pdf_bytes(content: bytes) -> OcrResult:
    if not settings.OCR_ENABLED or not is_ocr_available():
        return OcrResult(text="", page_count=0)
    from pdf2image import convert_from_bytes  # type: ignore
    import numpy as np  # type: ignore

    pages = convert_from_bytes(
        content,
        dpi=int(settings.OCR_DPI),
        first_page=1,
        last_page=max(1, int(settings.OCR_MAX_PDF_PAGES)),
        fmt="png",
    )
    engine = get_ocr_engine()
    all_texts: list[str] = []
    all_scores: list[float] = []
    for i, page in enumerate(pages, start=1):
        raw = engine.ocr(np.array(page.convert("RGB")), cls=True)
        texts, scores = _parse_paddle_result(raw)
        if texts:
            all_texts.append(f"[OCR Sayfa {i}]\n" + "\n".join(texts))
        all_scores.extend(scores)
    avg = (sum(all_scores) / len(all_scores)) if all_scores else None
    return OcrResult(text="\n\n".join(all_texts).strip(), page_count=len(pages), avg_confidence=avg)
