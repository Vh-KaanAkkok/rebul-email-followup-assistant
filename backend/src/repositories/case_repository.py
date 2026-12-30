"""İş Vakası (`CaseDTO`) ve Vaka-E-posta ilişkileri veri erişim katmanı."""
from __future__ import annotations

from typing import Any

from src.core.time_utils import normalize_iso_timestamp
from src.db.connection import dumps
from src.db.models.case import case_row_to_dto
from src.db.models.message import message_row_to_dto
from src.dto.case import CaseDTO
from src.dto.message import MessageDTO
from src.repositories.base import BaseRepository, new_id, now_iso
from src.repositories.message_repository import MessageRepository


class CaseRepository(BaseRepository):
    def create(self, data: dict[str, Any]) -> CaseDTO:
        case_id = data.get("id") or new_id("case")
        ts = now_iso()
        self.db.execute(
            """
            INSERT INTO cases (
                id, user_id, account_key, account_display, counterparty_type, title, summary,
                extracted_codes_json, status, priority_score, urgency, priority_reasons_json,
                has_manual_check_warning, manual_check_note, last_activity_at, created_at, closed_reason
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                case_id,
                data["user_id"],
                data["account_key"],
                data["account_display"],
                data.get("counterparty_type", "EXTERNAL_CUSTOMER"),
                data["title"],
                data.get("summary", ""),
                dumps(sorted(set(data.get("extracted_codes", [])))),
                data.get("status", "ACTIVE"),
                int(data.get("priority_score", 50)),
                data.get("urgency", "NORMAL"),
                dumps(data.get("priority_reasons", [])),
                1 if data.get("has_manual_check_warning") else 0,
                data.get("manual_check_note"),
                data.get("last_activity_at") or ts,
                ts,
                data.get("closed_reason"),
            ),
        )
        return self.get(data["user_id"], case_id)  # type: ignore[return-value]

    def update(self, user_id: str, case_id: str, patch: dict[str, Any]) -> CaseDTO | None:
        sets: list[str] = []
        vals: list[Any] = []
        json_cols = {"extracted_codes": "extracted_codes_json", "priority_reasons": "priority_reasons_json"}
        plain_cols = {
            "title", "summary", "status", "priority_score", "urgency",
            "manual_check_note", "last_activity_at", "closed_reason", "account_display",
        }
        for k, v in patch.items():
            if k in json_cols:
                sets.append(f"{json_cols[k]} = ?")
                vals.append(dumps(v))
            elif k == "has_manual_check_warning":
                sets.append("has_manual_check_warning = ?")
                vals.append(1 if v else 0)
            elif k in plain_cols:
                sets.append(f"{k} = ?")
                vals.append(v)
        if sets:
            vals.extend([user_id, case_id])
            self.db.execute(f"UPDATE cases SET {', '.join(sets)} WHERE user_id = ? AND id = ?", vals)
        return self.get(user_id, case_id)

    def get(self, user_id: str, case_id: str) -> CaseDTO | None:
        row = self.db.fetchone("SELECT * FROM cases WHERE user_id = ? AND id = ?", (user_id, case_id))
        return case_row_to_dto(row) if row else None

    def list(self, user_id: str, *, status: str | None = None, as_of: str | None = None) -> list[CaseDTO]:
        sql = "SELECT * FROM cases WHERE user_id = ?"
        params: list[Any] = [user_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        if as_of:
            sql += (
                " AND EXISTS (SELECT 1 FROM case_messages cm JOIN messages m ON m.id = cm.message_id "
                "WHERE cm.case_id = cases.id AND cm.user_id = ? AND m.sent_at <= ?)"
            )
            params.extend([user_id, normalize_iso_timestamp(as_of)])
        sql += " ORDER BY priority_score DESC, last_activity_at DESC"
        return [case_row_to_dto(r) for r in self.db.fetchall(sql, params)]

    def link_message(self, *, user_id: str, case_id: str, message_id: str, link_reason: str) -> None:
        if self.db.fetchone("SELECT 1 FROM case_messages WHERE case_id = ? AND message_id = ?", (case_id, message_id)):
            return
        self.db.execute(
            "INSERT INTO case_messages (case_id, message_id, user_id, link_reason, linked_at) VALUES (?,?,?,?,?)",
            (case_id, message_id, user_id, link_reason, now_iso()),
        )

    def list_messages(self, user_id: str, case_id: str, *, as_of: str | None = None) -> list[MessageDTO]:
        if as_of:
            rows = self.db.fetchall(
                """
                SELECT m.*, cm.link_reason
                FROM case_messages cm JOIN messages m ON m.id = cm.message_id
                WHERE cm.user_id = ? AND cm.case_id = ? AND m.sent_at <= ?
                ORDER BY m.sent_at ASC
                """,
                (user_id, case_id, normalize_iso_timestamp(as_of)),
            )
        else:
            rows = self.db.fetchall(
                """
                SELECT m.*, cm.link_reason
                FROM case_messages cm JOIN messages m ON m.id = cm.message_id
                WHERE cm.user_id = ? AND cm.case_id = ?
                ORDER BY m.sent_at ASC
                """,
                (user_id, case_id),
            )
        msg_repo = MessageRepository(self.db)
        return [message_row_to_dto(r, attachments=msg_repo.list_attachments(user_id, r["id"])) for r in rows]

    def find_by_conversation(self, user_id: str, conversation_id: str) -> list[CaseDTO]:
        if not conversation_id:
            return []
        rows = self.db.fetchall(
            """
            SELECT DISTINCT c.*
            FROM cases c
            JOIN case_messages cm ON cm.case_id = c.id
            JOIN messages m ON m.id = cm.message_id
            WHERE c.user_id = ? AND m.user_id = ? AND m.conversation_id = ?
            ORDER BY c.last_activity_at DESC
            """,
            (user_id, user_id, conversation_id),
        )
        return [case_row_to_dto(r) for r in rows]
