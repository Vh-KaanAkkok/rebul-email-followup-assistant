"""Uyarı (`AlertDTO`) veri erişim katmanı."""
from __future__ import annotations

from typing import Any

from src.core.time_utils import normalize_iso_timestamp
from src.db.models.communication import alert_row_to_dto
from src.dto.communication import AlertDTO
from src.repositories.base import BaseRepository, new_id, now_iso


class AlertRepository(BaseRepository):
    def create(self, data: dict[str, Any]) -> AlertDTO:
        if data.get("action_item_id"):
            dup = self.db.fetchone(
                "SELECT * FROM alerts WHERE user_id = ? AND action_item_id = ? AND alert_kind = ? AND status = 'ACTIVE'",
                (data["user_id"], data["action_item_id"], data["alert_kind"]),
            )
            if dup:
                return alert_row_to_dto(dup)
        aid = data.get("id") or new_id("alrt")
        self.db.execute(
            """
            INSERT INTO alerts (
                id, user_id, case_id, action_item_id, source_message_id, source_quote,
                alert_kind, severity, title, reason, is_red_line, status, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                aid,
                data["user_id"],
                data["case_id"],
                data.get("action_item_id"),
                data["source_message_id"],
                data.get("source_quote", ""),
                data["alert_kind"],
                data.get("severity", "HIGH"),
                data["title"],
                data["reason"],
                1 if data.get("is_red_line") else 0,
                data.get("status", "ACTIVE"),
                data.get("created_at") or now_iso(),
            ),
        )
        row = self.db.fetchone("SELECT * FROM alerts WHERE id = ?", (aid,))
        return alert_row_to_dto(row)  # type: ignore[arg-type]

    def list(self, user_id: str, *, status: str | None = "ACTIVE", as_of: str | None = None) -> list[AlertDTO]:
        sql = "SELECT * FROM alerts WHERE user_id = ?"
        params: list[Any] = [user_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        if as_of:
            sql += " AND created_at <= ?"
            params.append(normalize_iso_timestamp(as_of))
        sql += " ORDER BY is_red_line DESC, created_at DESC"
        return [alert_row_to_dto(r) for r in self.db.fetchall(sql, params)]

    def resolve_for_action(self, user_id: str, action_item_id: str, status: str = "RESOLVED") -> None:
        self.db.execute(
            "UPDATE alerts SET status = ? WHERE user_id = ? AND action_item_id = ? AND status = 'ACTIVE'",
            (status, user_id, action_item_id),
        )

    def resolve_for_case(self, user_id: str, case_id: str, status: str = "RESOLVED") -> None:
        self.db.execute(
            "UPDATE alerts SET status = ? WHERE user_id = ? AND case_id = ? AND status = 'ACTIVE'",
            (status, user_id, case_id),
        )

    def dismiss(self, user_id: str, alert_id: str) -> AlertDTO | None:
        self.db.execute("UPDATE alerts SET status = 'DISMISSED' WHERE user_id = ? AND id = ?", (user_id, alert_id))
        row = self.db.fetchone("SELECT * FROM alerts WHERE user_id = ? AND id = ?", (user_id, alert_id))
        return alert_row_to_dto(row) if row else None
