from __future__ import annotations

from typing import Any

from src.db.models.communication import draft_row_to_dto
from src.dto.communication import DraftDTO
from src.repositories.base import BaseRepository, new_id, now_iso


class DraftRepository(BaseRepository):
    def create(self, data: dict[str, Any]) -> DraftDTO:
        did = data.get("id") or new_id("drf")
        ts = now_iso()
        self.db.execute(
            """
            INSERT INTO drafts (
                id, user_id, case_id, action_item_id, draft_kind, recipient_email,
                subject, body, language, rationale_text, rationale_source_message_id,
                status, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                did,
                data["user_id"],
                data["case_id"],
                data.get("action_item_id"),
                data.get("draft_kind", "CUSTOMER_REPLY"),
                data.get("recipient_email", ""),
                data["subject"],
                data["body"],
                data.get("language", "tr"),
                data.get("rationale_text", ""),
                data.get("rationale_source_message_id"),
                "PENDING",
                ts,
                ts,
            ),
        )
        dto = self.get(data["user_id"], did)
        if not dto or dto is None:
            raise RuntimeError(f"Draft creation failed for user {data['user_id']} and draft id {did}")
        return dto

    def get(self, user_id: str, draft_id: str) -> DraftDTO | None:
        row = self.db.fetchone("SELECT * FROM drafts WHERE user_id = ? AND id = ?", (user_id, draft_id))
        return draft_row_to_dto(row) if row else None

    def list(self, user_id: str, *, case_id: str | None = None) -> list[DraftDTO]:
        if case_id:
            rows = self.db.fetchall(
                "SELECT * FROM drafts WHERE user_id = ? AND case_id = ? ORDER BY created_at DESC",
                (user_id, case_id),
            )
        else:
            rows = self.db.fetchall("SELECT * FROM drafts WHERE user_id = ? ORDER BY created_at DESC LIMIT 50", (user_id,))
        return [draft_row_to_dto(r) for r in rows]

    def update(self, user_id: str, draft_id: str, patch: dict[str, Any]) -> DraftDTO | None:
        sets: list[str] = []
        vals: list[Any] = []
        for k in ("subject", "body", "status"):
            if patch.get(k) is not None:
                sets.append(f"{k} = ?")
                vals.append(patch[k])
        if sets:
            sets.append("updated_at = ?")
            vals.append(now_iso())
            vals.extend([user_id, draft_id])
            self.db.execute(f"UPDATE drafts SET {', '.join(sets)} WHERE user_id = ? AND id = ?", vals)
        return self.get(user_id, draft_id)
