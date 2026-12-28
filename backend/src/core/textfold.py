"""Türkçe metin katlama (fold) — Trupt_kopya'dan devralınan tek kaynak.

Önce translate, sonra lower: Python `.lower()` 'İ' karakterini 'i' + U+0307'ye
böler; önce ASCII'ye çevrilerek hem Python hem SQL tarafında birebir eşleşme sağlanır.
"""
from __future__ import annotations

_FROM = "ıİşŞğĞüÜöÖçÇâÂîÎûÛ"
_TO = "iIsSgGuUoOcCaAiIuU"

_TR_TABLE = str.maketrans(_FROM, _TO)


def tr_fold(s: str | None) -> str:
    return (s or "").translate(_TR_TABLE).lower()
