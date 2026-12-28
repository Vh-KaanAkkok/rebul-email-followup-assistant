"""Kullanıcı ve Profil veri erişim katmanı (`UserDTO`, `UserProfileDTO`)."""
from __future__ import annotations

from typing import Any

from src.db.connection import dumps
from src.db.models.user import profile_row_to_dto, user_row_to_dto
from src.dto.user import UserDTO, UserProfileDTO
from src.repositories.base import BaseRepository, now_iso


class UserRepository(BaseRepository):
    def upsert_user(
        self,
        *,
        user_id: str,
        email: str,
        full_name: str,
        role_profile: str,
        password_hash: str,
    ) -> UserDTO:
        existing = self.db.fetchone("SELECT * FROM users WHERE id = ? OR email = ?", (user_id, email.lower()))
        if existing:
            return user_row_to_dto(existing)
        self.db.execute(
            "INSERT INTO users (id, email, full_name, role_profile, password_hash, created_at) VALUES (?,?,?,?,?,?)",
            (user_id, email.lower(), full_name, role_profile, password_hash, now_iso()),
        )
        self.ensure_profile(user_id=user_id, user_email=email.lower())
        return self.get_user_by_id(user_id)  # type: ignore[return-value]

    def get_user_by_email(self, email: str) -> UserDTO | None:
        row = self.db.fetchone("SELECT * FROM users WHERE email = ?", (email.lower().strip(),))
        return user_row_to_dto(row) if row else None

    def get_user_by_id(self, user_id: str) -> UserDTO | None:
        row = self.db.fetchone("SELECT * FROM users WHERE id = ?", (user_id,))
        return user_row_to_dto(row) if row else None

    def list_users(self) -> list[UserDTO]:
        rows = self.db.fetchall("SELECT id, email, full_name, role_profile, created_at FROM users ORDER BY created_at ASC")
        return [user_row_to_dto(r) for r in rows]

    def ensure_profile(self, *, user_id: str, user_email: str) -> UserProfileDTO:
        row = self.db.fetchone("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,))
        if not row:
            self.db.execute(
                "INSERT INTO user_profiles (user_id, user_email, updated_at) VALUES (?,?,?)",
                (user_id, user_email.lower(), now_iso()),
            )
            row = self.db.fetchone("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,))
        return profile_row_to_dto(row)  # type: ignore[arg-type]

    def get_profile(self, user_id: str) -> UserProfileDTO:
        row = self.db.fetchone("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,))
        if not row:
            user = self.get_user_by_id(user_id)
            return self.ensure_profile(user_id=user_id, user_email=user.email if user else "")
        return profile_row_to_dto(row)

    def update_profile(self, user_id: str, patch: dict[str, Any]) -> UserProfileDTO:
        self.get_profile(user_id)
        mapping = {
            "vip_accounts": ("vip_accounts_json", True),
            "priority_internal_contacts": ("priority_internal_json", True),
            "sla_data_request_hours": ("sla_data_request_hours", False),
            "sla_internal_followup_hours": ("sla_internal_followup_hours", False),
            "sla_vip_ack_hours": ("sla_vip_ack_hours", False),
            "briefing_hours": ("briefing_hours_json", True),
            "work_start_hour": ("work_start_hour", False),
            "work_end_hour": ("work_end_hour", False),
            "work_days": ("work_days_json", True),
            "exclude_folders": ("exclude_folders_json", True),
            "exclude_senders": ("exclude_senders_json", True),
            "archive_folders_mean_closed": ("archive_folders_mean_closed", False),
            "tone_samples": ("tone_samples_json", True),
            "feedback_rules": ("feedback_rules_json", True),
        }
        sets: list[str] = []
        vals: list[Any] = []
        for k, v in patch.items():
            if v is None or k not in mapping:
                continue
            col, is_json = mapping[k]
            sets.append(f"{col} = ?")
            if col == "archive_folders_mean_closed":
                vals.append(1 if v else 0)
            elif is_json:
                vals.append(dumps(v))
            else:
                vals.append(v)
        if sets:
            sets.append("updated_at = ?")
            vals.append(now_iso())
            vals.append(user_id)
            self.db.execute(f"UPDATE user_profiles SET {', '.join(sets)} WHERE user_id = ?", vals)
        return self.get_profile(user_id)
