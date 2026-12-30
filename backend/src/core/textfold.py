from __future__ import annotations

_FROM = "ıİşŞğĞüÜöÖçÇâÂîÎûÛ"
_TO = "iIsSgGuUoOcCaAiIuU"

_TR_TABLE = str.maketrans(_FROM, _TO)


def tr_fold(s: str | None) -> str:
    return (s or "").translate(_TR_TABLE).lower()
