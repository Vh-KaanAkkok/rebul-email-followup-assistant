"""Kullanıcı profil ve SLA özelleştirme uç noktaları (UC-02)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from src.api.deps import get_current_user, get_db_connection
from src.db.connection import DBConnection
from src.repositories.user_repository import UserRepository
from src.schemas.profile import ProfileResponse, ProfileUpdateRequest

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileResponse)
def get_profile(
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> ProfileResponse:
    return ProfileResponse.model_validate(UserRepository(db).get_profile(user["id"]), from_attributes=True)


@router.patch("", response_model=ProfileResponse)
def update_profile(
    req: ProfileUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> ProfileResponse:
    return ProfileResponse.model_validate(
        UserRepository(db).update_profile(user["id"], req.model_dump(exclude_none=True)),
        from_attributes=True,
    )
