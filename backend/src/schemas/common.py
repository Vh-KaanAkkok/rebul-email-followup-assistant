"""Ortak sistem ve hata yanıt şemaları."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    llm_provider: str
    azure_configured: bool
    ocr_enabled: bool
    auto_send_enabled: bool


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str
    context: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    detail: str
    error: ErrorDetail
