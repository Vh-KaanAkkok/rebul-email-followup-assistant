"""Kullanıcı profil ve SLA ayar şemaları."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class ProfileUpdateRequest(BaseModel):
    vip_accounts: list[str] | None = None
    priority_internal_contacts: list[str] | None = None
    sla_data_request_hours: int | None = Field(default=None, ge=1, le=72)
    sla_internal_followup_hours: int | None = Field(default=None, ge=4, le=168)
    sla_vip_ack_hours: int | None = Field(default=None, ge=1, le=48)
    briefing_hours: list[str] | None = None
    work_start_hour: int | None = Field(default=None, ge=0, le=23)
    work_end_hour: int | None = Field(default=None, ge=1, le=24)
    work_days: list[int] | None = None
    exclude_folders: list[str] | None = None
    exclude_senders: list[str] | None = None
    archive_folders_mean_closed: bool | None = None


class ProfileResponse(BaseModel):
    user_id: str
    user_email: str
    vip_accounts: list[str]
    priority_internal_contacts: list[str]
    sla_data_request_hours: int
    sla_internal_followup_hours: int
    sla_vip_ack_hours: int
    briefing_hours: list[str]
    work_start_hour: int
    work_end_hour: int
    work_days: list[int]
    exclude_folders: list[str]
    exclude_senders: list[str]
    archive_folders_mean_closed: bool
    tone_samples: dict[str, list[str]]
    feedback_rules: list[dict[str, Any]]
    updated_at: str
