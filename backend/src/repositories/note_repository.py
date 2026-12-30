"""Kişisel Muhatap Notu (`CounterpartyNoteDTO`) ve Geri Bildirim (`FeedbackEventDTO`) veri erişim katmanı."""
from __future__ import annotations

from typing import Any

from src.core.textfold import tr_fold
from src.core.time_utils import normalize_iso_timestamp
from src.db.models.memory import feedback_row_to_dto, note_row_to_dto
from src.dto.memory import CounterpartyNoteDTO, FeedbackEventDTO
from src.repositories.base import BaseRepository, new_id, now_iso


class NoteRepository(BaseRepository):
    def create_note(self, data: dict[str, Any]) -> CounterpartyNoteDTO:
        account_key = tr_fold(data["account_key"]).strip()
        existing = self.db.fetchall(
            "SELECT * FROM counterparty_notes WHERE user_id = ? AND account_key = ?",
            (data["user_id"], account_key),
        )
        new_fold = tr_fold(data["insight_text"])
        for row in existing:
            same_source = data.get("source_message_id") and row["source_message_id"] == data.get("source_message_id")
            same_text = tr_fold(row["insight_text"]) == new_fold
            if same_source or same_text:
                if row["user_verified"] or row["dismissed"] or not data.get("user_verified"):
                    return note_row_to_dto(row)

        nid = data.get("id") or new_id("note")
        ts = now_iso()
        self.db.execute(
            """
            INSERT INTO counterparty_notes (
                id, user_id, account_key, contact_email, category, insight_text,
                source_message_id, source_date, source_quote, user_verified, dismissed,
                created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                nid,
                data["user_id"],
                account_key,
                (data.get("contact_email") or "").lower() or None,
                data.get("category", "SENSITIVITY"),
                data["insight_text"].strip(),
                data.get("source_message_id"),
                data.get("source_date"),
                data.get("source_quote"),
                1 if data.get("user_verified") else 0,
                0,
                ts,
                ts,
            ),
        )
        row = self.db.fetchone("SELECT * FROM counterparty_notes WHERE id = ?", (nid,))
        return note_row_to_dto(row)  # type: ignore[arg-type]

    def list_notes(
        self,
        user_id: str,
        *,
        account_key: str | None = None,
        include_dismissed: bool = False,
        as_of: str | None = None,
    ) -> list[CounterpartyNoteDTO]:
        sql = "SELECT * FROM counterparty_notes WHERE user_id = ?"
        params: list[Any] = [user_id]
        if account_key:
            sql += " AND account_key = ?"
            params.append(tr_fold(account_key).strip())
        if not include_dismissed:
            sql += " AND dismissed = 0"
        if as_of:
            sql += " AND (source_date IS NULL OR source_date <= ?)"
            params.append(normalize_iso_timestamp(as_of))
        sql += " ORDER BY user_verified DESC, updated_at DESC"
        return [note_row_to_dto(r) for r in self.db.fetchall(sql, params)]

    def update_note(self, user_id: str, note_id: str, patch: dict[str, Any]) -> CounterpartyNoteDTO | None:
        sets: list[str] = []
        vals: list[Any] = []
        if patch.get("insight_text") is not None:
            sets.append("insight_text = ?")
            vals.append(patch["insight_text"].strip())
        if patch.get("category") is not None:
            sets.append("category = ?")
            vals.append(patch["category"])
        if patch.get("user_verified") is not None:
            sets.append("user_verified = ?")
            vals.append(1 if patch["user_verified"] else 0)
        if patch.get("dismissed") is not None:
            sets.append("dismissed = ?")
            vals.append(1 if patch["dismissed"] else 0)
        if sets:
            sets.append("updated_at = ?")
            vals.append(now_iso())
            vals.extend([user_id, note_id])
            self.db.execute(f"UPDATE counterparty_notes SET {', '.join(sets)} WHERE user_id = ? AND id = ?", vals)
        row = self.db.fetchone("SELECT * FROM counterparty_notes WHERE user_id = ? AND id = ?", (user_id, note_id))
        return note_row_to_dto(row) if row else None

    def add_feedback(self, data: dict[str, Any]) -> FeedbackEventDTO:
        fid = new_id("fbk")
        ts = now_iso()
        self.db.execute(
            """
            INSERT INTO feedback_events (id, user_id, target_type, target_id, feedback_kind, comment, created_at)
            VALUES (?,?,?,?,?,?,?)
            """,
            (fid, data["user_id"], data["target_type"], data["target_id"], data["feedback_kind"], data.get("comment"), ts),
        )
        row = self.db.fetchone("SELECT * FROM feedback_events WHERE id = ?", (fid,))
        return feedback_row_to_dto(row)  # type: ignore[arg-type]
