"""Kimlik doğrulama ve veritabanı FastAPI bağımlılıkları."""
from __future__ import annotations

from typing import Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.core.exceptions import UnauthorizedError
from src.core.security import decode_access_token
from src.db.connection import DBConnection, get_db
from src.repositories.user_repository import UserRepository

_bearer = HTTPBearer(auto_error=False)


def get_db_connection() -> DBConnection:
    return get_db()


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    if not creds or not creds.credentials:
        raise UnauthorizedError("Oturum açmanız gerekiyor.")
    payload = decode_access_token(creds.credentials)
    if not payload or not payload.get("sub"):
        raise UnauthorizedError("Geçersiz veya süresi dolmuş oturum.")
    user = UserRepository(db).get_user_by_id(payload["sub"])
    if not user:
        raise UnauthorizedError("Kullanıcı bulunamadı.")
    return user
