"""`users` ve `user_profiles` veritabanı tablo modelleri."""
from __future__ import annotations

import json
from typing import Any

from src.dto.user import UserDTO, UserProfileDTO

USERS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    role_profile TEXT NOT NULL DEFAULT 'SALES',
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""

USER_PROFILES_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS user_profiles (
    user_id TEXT PRIMARY KEY,
    user_email TEXT NOT NULL,
    vip_accounts_json TEXT NOT NULL DEFAULT '[]',
    priority_internal_json TEXT NOT NULL DEFAULT '[]',
    sla_data_request_hours INTEGER NOT NULL DEFAULT 8,
    sla_internal_followup_hours INTEGER NOT NULL DEFAULT 36,
    sla_vip_ack_hours INTEGER NOT NULL DEFAULT 4,
    briefing_hours_json TEXT NOT NULL DEFAULT '["08:30","13:00","17:30"]',
    work_start_hour INTEGER NOT NULL DEFAULT 9,
    work_end_hour INTEGER NOT NULL DEFAULT 18,
    work_days_json TEXT NOT NULL DEFAULT '[0,1,2,3,4]',
    exclude_folders_json TEXT NOT NULL DEFAULT '["Kişisel","İK","HR","Gizli","Personal"]',
    exclude_senders_json TEXT NOT NULL DEFAULT '[]',
    archive_folders_mean_closed INTEGER NOT NULL DEFAULT 1,
    tone_samples_json TEXT NOT NULL DEFAULT '{}',
    feedback_rules_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
)
"""


def _loads(val: str | None, default: Any) -> Any:
    if not val:
        return default
    try:
        return json.loads(val)
    except Exception:
        return default


def user_row_to_dto(row: dict[str, Any]) -> UserDTO:
    return UserDTO(
        id=row["id"],
        email=row["email"],
        full_name=row["full_name"],
        role_profile=row["role_profile"],
        password_hash=row.get("password_hash", ""),
        created_at=row.get("created_at", ""),
    )


def profile_row_to_dto(row: dict[str, Any]) -> UserProfileDTO:
    return UserProfileDTO(
        user_id=row["user_id"],
        user_email=row["user_email"],
        vip_accounts=_loads(row["vip_accounts_json"], []),
        priority_internal_contacts=_loads(row["priority_internal_json"], []),
        sla_data_request_hours=int(row["sla_data_request_hours"]),
        sla_internal_followup_hours=int(row["sla_internal_followup_hours"]),
        sla_vip_ack_hours=int(row["sla_vip_ack_hours"]),
        briefing_hours=_loads(row["briefing_hours_json"], ["08:30", "13:00", "17:30"]),
        work_start_hour=int(row["work_start_hour"]),
        work_end_hour=int(row["work_end_hour"]),
        work_days=_loads(row["work_days_json"], [0, 1, 2, 3, 4]),
        exclude_folders=_loads(row["exclude_folders_json"], []),
        exclude_senders=_loads(row["exclude_senders_json"], []),
        archive_folders_mean_closed=bool(row["archive_folders_mean_closed"]),
        tone_samples=_loads(row["tone_samples_json"], {}),
        feedback_rules=_loads(row["feedback_rules_json"], []),
        updated_at=row["updated_at"],
    )
