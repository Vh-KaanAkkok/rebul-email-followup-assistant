"""Ek dosya çıkarımı (PDF + PaddleOCR fallback, XLSX, DOCX + tablolar, CSV, TXT).

Trupt_kopya'daki `attachment_extractor.py` üzerine kurulu:
- sha256 hash ile tekrarlı ekleri tekilleştirme,
- Küçük satır-içi imza görsellerini (inline logo) otomatik atlama,
- Parola korumalı / bozuk eklerde pipeline'ı çökertmeden manuel kontrol uyarısı üretme (UC-08).
"""
from __future__ import annotations

import csv
import hashlib
import io
import logging
import re
from dataclasses import dataclass, field
from typing import Literal

from src.core.config import settings
from src.integrations.ocr import OcrResult, is_ocr_available, ocr_image_bytes, ocr_pdf_bytes

logger = logging.getLogger(__name__)

_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp")
_IMAGE_CTYPES = {"image/png", "image/jpeg", "image/jpg", "image/tiff", "image/bmp", "image/webp"}
_SMALL_INLINE_IMAGE_BYTES = 25 * 1024  # 25 KB altı inline imza logoları atlanır


@dataclass(slots=True)
class AttachmentExtraction:
    filename: str
    file_type: str
    sha256_hash: str
    byte_size: int
    status: Literal["PROCESSED", "SKIPPED", "FAILED", "MANUAL_CHECK"] = "PROCESSED"
    extracted_text: str | None = None
    ocr_used: bool = False
    ocr_confidence: float | None = None
    metadata: dict = field(default_factory=dict)
    warning: str | None = None

    @property
    def has_text(self) -> bool:
        return bool((self.extracted_text or "").strip())


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _detect_file_type(name: str, ctype: str) -> str:
    if name.endswith(".pdf") or ctype == "application/pdf":
        return "pdf"
    if name.endswith(_IMAGE_EXTENSIONS) or ctype in _IMAGE_CTYPES:
        return "image"
    if name.endswith(".docx"):
        return "docx"
    if name.endswith(".xlsx"):
        return "xlsx"
    if name.endswith(".csv"):
        return "csv"
    if name.endswith(".txt") or ctype.startswith("text/"):
        return "txt"
    return name.rsplit(".", 1)[-1] if "." in name else (ctype or "unknown")


def _rows_to_selfdescribing(rows) -> str:
    out: list[str] = []
    header: list[str] | None = None
    for row in rows:
        cells = ["" if c is None else str(c).strip() for c in row]
        while cells and cells[-1] == "":
            cells.pop()
        nonempty = [c for c in cells if c]
        if not nonempty:
            continue
        is_header = len(nonempty) >= 2 and not any(re.fullmatch(r"[\d.,%]+", c) for c in nonempty)
        if header is None and is_header:
            header = cells
            out.append(" | ".join(nonempty))
            continue
        if header and len(cells) >= 2:
            pairs = []
            for i, c in enumerate(cells):
                if not c:
                    continue
                lbl = header[i] if i < len(header) and header[i] else f"Kolon{i + 1}"
                pairs.append(f"{lbl}: {c}")
            out.append(" | ".join(pairs))
        else:
            out.append(" | ".join(nonempty))
    return "\n".join(out).strip()


def extract_attachment(
    filename: str,
    content: bytes,
    content_type: str = "",
    *,
    is_inline: bool = False,
) -> AttachmentExtraction:
    original_name = filename or "ek_dosya"
    name = original_name.lower()
    ctype = (content_type or "").lower().split(";")[0].strip()
    file_type = _detect_file_type(name, ctype)
    digest = compute_sha256(content)
    byte_size = len(content)

    # İmza içi küçük logoları atla
    if is_inline and file_type == "image" and byte_size < _SMALL_INLINE_IMAGE_BYTES:
        return AttachmentExtraction(
            filename=original_name,
            file_type=file_type,
            sha256_hash=digest,
            byte_size=byte_size,
            status="SKIPPED",
            metadata={"reason": "inline_signature_image"},
        )

    try:
        if file_type == "pdf":
            return _extract_pdf(original_name, content, digest, byte_size)
        if file_type == "image":
            return _extract_image(original_name, content, digest, byte_size)
        if file_type == "docx":
            import docx

            doc = docx.Document(io.BytesIO(content))
            parts = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
            for tbl in doc.tables:
                t = _rows_to_selfdescribing([[cell.text for cell in row.cells] for row in tbl.rows])
                if t:
                    parts.append(t)
            return AttachmentExtraction(
                filename=original_name,
                file_type="docx",
                sha256_hash=digest,
                byte_size=byte_size,
                extracted_text="\n".join(parts).strip() or None,
                metadata={"method": "docx"},
            )
        if file_type == "xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
            parts = []
            for sheet in wb.worksheets:
                t = _rows_to_selfdescribing(sheet.iter_rows(values_only=True))
                if t:
                    parts.append(f"[{sheet.title}]\n{t}")
            return AttachmentExtraction(
                filename=original_name,
                file_type="xlsx",
                sha256_hash=digest,
                byte_size=byte_size,
                extracted_text="\n\n".join(parts).strip() or None,
                metadata={"method": "xlsx"},
            )
        if file_type == "csv":
            rows = list(csv.reader(io.StringIO(content.decode("utf-8", errors="replace"))))
            return AttachmentExtraction(
                filename=original_name,
                file_type="csv",
                sha256_hash=digest,
                byte_size=byte_size,
                extracted_text=_rows_to_selfdescribing(rows) or None,
                metadata={"method": "csv"},
            )
        if file_type == "txt" or ctype.startswith("text/"):
            return AttachmentExtraction(
                filename=original_name,
                file_type="txt",
                sha256_hash=digest,
                byte_size=byte_size,
                extracted_text=content.decode("utf-8", errors="replace").strip() or None,
                metadata={"method": "text"},
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Ek okunamadi [%s]: %s", original_name, exc)
        return AttachmentExtraction(
            filename=original_name,
            file_type=file_type,
            sha256_hash=digest,
            byte_size=byte_size,
            status="FAILED",
            metadata={"method": "failed", "error": str(exc)[:300]},
            warning=f"Okunamayan veya parola korumalı ek tespit edildi ({original_name}) — manuel kontrol önerilir.",
        )

    return AttachmentExtraction(
        filename=original_name,
        file_type=file_type,
        sha256_hash=digest,
        byte_size=byte_size,
        status="MANUAL_CHECK",
        metadata={"method": "unsupported", "content_type": ctype},
        warning=f"Desteklenmeyen ek formatı ({original_name}) — manuel kontrol önerilir.",
    )


def _extract_pdf(filename: str, content: bytes, digest: str, byte_size: int) -> AttachmentExtraction:
    from pypdf import PdfReader

    digital_text = ""
    page_count = 0
    encrypted = False
    try:
        reader = PdfReader(io.BytesIO(content))
        if getattr(reader, "is_encrypted", False):
            encrypted = True
        else:
            page_count = len(reader.pages)
            digital_text = "\n".join((p.extract_text() or "") for p in reader.pages).strip()
    except Exception as exc:  # noqa: BLE001
        if "encrypt" in str(exc).lower() or "password" in str(exc).lower():
            encrypted = True
        else:
            logger.info("PDF dijital okuma basarisiz, OCR denenebilir [%s]: %s", filename, exc)

    if encrypted:
        return AttachmentExtraction(
            filename=filename,
            file_type="pdf",
            sha256_hash=digest,
            byte_size=byte_size,
            status="FAILED",
            metadata={"method": "encrypted_pdf"},
            warning=f"Parola korumalı PDF tespit edildi ({filename}) — manuel kontrol önerilir.",
        )

    if digital_text and len(digital_text) >= int(settings.OCR_MIN_TEXT_CHARS):
        return AttachmentExtraction(
            filename=filename,
            file_type="pdf",
            sha256_hash=digest,
            byte_size=byte_size,
            extracted_text=digital_text,
            ocr_used=False,
            metadata={"method": "pypdf", "page_count": page_count, "digital_chars": len(digital_text)},
        )

    if settings.OCR_ENABLED and is_ocr_available():
        res: OcrResult = ocr_pdf_bytes(content)
        combined = "\n\n".join(p for p in (digital_text, res.text) if p).strip()
        return AttachmentExtraction(
            filename=filename,
            file_type="pdf",
            sha256_hash=digest,
            byte_size=byte_size,
            status="PROCESSED" if combined else "MANUAL_CHECK",
            extracted_text=combined or None,
            ocr_used=True,
            ocr_confidence=res.avg_confidence,
            metadata={"method": "paddleocr", "page_count": page_count or res.page_count},
            warning=None if combined else f"Taranmış PDF'ten metin çıkarılamadı ({filename}) — manuel kontrol önerilir.",
        )

    return AttachmentExtraction(
        filename=filename,
        file_type="pdf",
        sha256_hash=digest,
        byte_size=byte_size,
        status="PROCESSED" if digital_text else "MANUAL_CHECK",
        extracted_text=digital_text or None,
        ocr_used=False,
        metadata={"method": "pypdf", "ocr_runtime_available": is_ocr_available()},
        warning=None if digital_text else f"Taranmış PDF tespit edildi ({filename}); OCR motoru Docker/PaddleOCR ortamında çalışır — manuel kontrol önerilir.",
    )


def _extract_image(filename: str, content: bytes, digest: str, byte_size: int) -> AttachmentExtraction:
    if settings.OCR_ENABLED and is_ocr_available():
        res = ocr_image_bytes(content)
        return AttachmentExtraction(
            filename=filename,
            file_type="image",
            sha256_hash=digest,
            byte_size=byte_size,
            status="PROCESSED" if res.text else "MANUAL_CHECK",
            extracted_text=res.text or None,
            ocr_used=True,
            ocr_confidence=res.avg_confidence,
            metadata={"method": "paddleocr"},
            warning=None if res.text else f"Görsel ekten metin çıkarılamadı ({filename}) — manuel kontrol önerilir.",
        )
    return AttachmentExtraction(
        filename=filename,
        file_type="image",
        sha256_hash=digest,
        byte_size=byte_size,
        status="MANUAL_CHECK",
        ocr_used=False,
        metadata={"method": "image", "ocr_runtime_available": is_ocr_available()},
        warning=f"Belge görseli tespit edildi ({filename}); PaddleOCR Docker ortamında çalışır — manuel kontrol önerilir.",
    )
