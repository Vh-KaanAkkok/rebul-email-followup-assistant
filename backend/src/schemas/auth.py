"""Kimlik doğrulama istek/yanıt şemaları."""
from __future__ import annotations

from pydantic import BaseModel


class LoginRequest(BaseModel):
    email: str
    password: str


class UserSummary(BaseModel):
    id: str
    email: str
    full_name: str
    role_profile: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary


class DemoProfilesResponse(BaseModel):
    profiles: list[UserSummary]
