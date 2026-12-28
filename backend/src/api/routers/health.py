"""Sağlık kontrolü uç noktası."""
from __future__ import annotations

from fastapi import APIRouter

from src.ai.provider import get_llm_provider
from src.core.config import settings
from src.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        llm_provider=get_llm_provider().name,
        azure_configured=settings.azure_configured,
        ocr_enabled=settings.OCR_ENABLED,
        auto_send_enabled=False,  # ADR-0004: Mimari olarak kesin yasak
    )
