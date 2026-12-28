"""Kullanıcı ve Profil DTO'ları."""
from __future__ import annotations

from typing import Any
from pydantic import Field

from src.dto.base import BaseDTO


class UserDTO(BaseDTO):
    id: str
    email: str
    full_name: str
    role_profile: str
    password_hash: str = ""
    created_at: str = ""


class UserProfileDTO(BaseDTO):
    user_id: str
    user_email: str
    vip_accounts: list[str] = Field(default_factory=list)
    priority_internal_contacts: list[str] = Field(default_factory=list)
    sla_data_request_hours: int = 8
    sla_internal_followup_hours: int = 36
    sla_vip_ack_hours: int = 4
    briefing_hours: list[str] = Field(default_factory=lambda: ["08:30", "13:00", "17:30"])
    work_start_hour: int = 9
    work_end_hour: int = 18
    work_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    exclude_folders: list[str] = Field(default_factory=list)
    exclude_senders: list[str] = Field(default_factory=list)
    archive_folders_mean_closed: bool = True
    tone_samples: dict[str, list[str]] = Field(default_factory=dict)
    feedback_rules: list[dict[str, Any]] = Field(default_factory=list)
    updated_at: str = ""
