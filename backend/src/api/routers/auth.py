"""Kimlik doğrulama ve demo profil listesi uç noktaları."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from src.api.deps import get_current_user, get_db_connection
from src.core.exceptions import UnauthorizedError
from src.core.security import create_access_token, verify_password
from src.db.connection import DBConnection
from src.repositories.user_repository import UserRepository
from src.schemas.auth import DemoProfilesResponse, LoginRequest, LoginResponse, UserSummary

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, db: DBConnection = Depends(get_db_connection)) -> LoginResponse:
    user = UserRepository(db).get_user_by_email(req.email)
    if not user or not verify_password(req.password, user["password_hash"]):
        raise UnauthorizedError("E-posta veya şifre hatalı.")
    token = create_access_token(user["id"], user["email"], user["role_profile"])
    return LoginResponse(
        access_token=token,
        user=UserSummary(
            id=user["id"],
            email=user["email"],
            full_name=user["full_name"],
            role_profile=user["role_profile"],
        ),
    )


@router.get("/me", response_model=UserSummary)
def me(user: dict[str, Any] = Depends(get_current_user)) -> UserSummary:
    return UserSummary(
        id=user["id"],
        email=user["email"],
        full_name=user["full_name"],
        role_profile=user["role_profile"],
    )


@router.get("/demo-profiles", response_model=DemoProfilesResponse)
def demo_profiles(db: DBConnection = Depends(get_db_connection)) -> DemoProfilesResponse:
    users = UserRepository(db).list_users()
    return DemoProfilesResponse(profiles=[UserSummary.model_validate(u, from_attributes=True) for u in users])
