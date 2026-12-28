"""Merkezi uygulama hata hiyerarşisi ve FastAPI global hata yakalayıcıları.

Tüm servis ve router katmanları ham `HTTPException` yerine bu anlamlı hata
sınıflarını fırlatır. Yanıt formatı hem standart `detail` alanını hem de
yapısal `error` (`code`, `message`, `request_id`) bloğunu içerir.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.core.logging import request_id_var

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Tüm beklenen iş ve uygulama hatalarının taban sınıfı."""

    status_code: int = 400
    code: str = "app_error"

    def __init__(
        self,
        detail: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code
        self.context = context or {}


class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ValidationDomainError(AppError):
    status_code = 422
    code = "validation_error"


class ConfigurationError(AppError):
    status_code = 400
    code = "configuration_error"


class IntegrationError(AppError):
    status_code = 502
    code = "integration_error"


class UnsupportedEmailPayloadError(TypeError):
    """Arşiv e-postasındaki desteklenmeyen payload türü için hata."""


def register_exception_handlers(app: FastAPI) -> None:
    """FastAPI uygulamasına merkezi hata yakalayıcılarını bağlar."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        req_id = request_id_var.get()
        if exc.status_code >= 500:
            logger.error("AppError [%s]: %s", exc.code, exc.detail)
        else:
            logger.info("AppError [%s] (%d): %s", exc.code, exc.status_code, exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "error": {
                    "code": exc.code,
                    "message": exc.detail,
                    "request_id": req_id,
                    **({"context": exc.context} if exc.context else {}),
                },
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        req_id = request_id_var.get()
        logger.exception("Beklenmeyen sunucu hatası (request_id=%s): %s", req_id, exc)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Beklenmeyen bir sunucu hatası oluştu.",
                "error": {
                    "code": "internal_server_error",
                    "message": "Beklenmeyen bir sunucu hatası oluştu.",
                    "request_id": req_id,
                },
            },
        )
