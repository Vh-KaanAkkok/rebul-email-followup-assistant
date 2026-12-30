"""Aksiyon Maddesi (`ActionItemDTO`) veri erişim katmanı."""
from __future__ import annotations

from typing import Any

from src.core.time_utils import normalize_iso_timestamp
from src.db.models.case import action_row_to_dto
from src.dto.case import ActionItemDTO
from src.repositories.base import BaseRepository, new_id, now_iso


class ActionRepository(BaseRepository):
    def create(self, data: dict[str, Any]) -> ActionItemDTO:
        aid = data.get("id") or new_id("act")
        self.db.execute(
            """
            INSERT INTO action_items (
                id, user_id, case_id, source_message_id, source_quote, description,
                action_type, ball_in_court, waiting_on, urgency, is_red_line,
                start_at, deadline_at, deadline_source, state, checkpoint_stage,
                next_check_at, last_notified_at, closed_at, closed_reason, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                aid,
                data["user_id"],
                data["case_id"],
                data["source_message_id"],
                data.get("source_quote", ""),
                data["description"],
                data.get("action_type", "GENERAL"),
                data.get("ball_in_court", "ME"),
                data.get("waiting_on", ""),
                data.get("urgency", "NORMAL"),
                1 if data.get("is_red_line") else 0,
                data["start_at"],
                data["deadline_at"],
                data.get("deadline_source", "DEFAULT_SLA"),
                data.get("state", "OPEN"),
                int(data.get("checkpoint_stage", 0)),
                data.get("next_check_at"),
                data.get("last_notified_at"),
                data.get("closed_at"),
                data.get("closed_reason"),
                now_iso(),
            ),
        )
        return self.get(data["user_id"], aid)  # type: ignore[return-value]

    def get(self, user_id: str, action_id: str) -> ActionItemDTO | None:
        row = self.db.fetchone("SELECT * FROM action_items WHERE user_id = ? AND id = ?", (user_id, action_id))
        return action_row_to_dto(row) if row else None

    def update(self, user_id: str, action_id: str, patch: dict[str, Any]) -> ActionItemDTO | None:
        allowed = {
            "description", "action_type", "ball_in_court", "waiting_on", "urgency",
            "start_at", "deadline_at", "deadline_source", "state", "checkpoint_stage",
            "next_check_at", "last_notified_at", "closed_at", "closed_reason",
        }
        sets: list[str] = []
        vals: list[Any] = []
        for k, v in patch.items():
            if k == "is_red_line":
                sets.append("is_red_line = ?")
                vals.append(1 if v else 0)
            elif k in allowed:
                sets.append(f"{k} = ?")
                vals.append(v)
        if sets:
            vals.extend([user_id, action_id])
            self.db.execute(f"UPDATE action_items SET {', '.join(sets)} WHERE user_id = ? AND id = ?", vals)
        return self.get(user_id, action_id)

    def list(
        self,
        user_id: str,
        *,
        case_id: str | None = None,
        states: list[str] | None = None,
        as_of: str | None = None,
    ) -> list[ActionItemDTO]:
        sql = "SELECT * FROM action_items WHERE user_id = ?"
        params: list[Any] = [user_id]
        if case_id:
            sql += " AND case_id = ?"
            params.append(case_id)
        if states:
            sql += f" AND state IN ({','.join('?' for _ in states)})"
            params.extend(states)
        if as_of:
            sql += " AND start_at <= ?"
            params.append(normalize_iso_timestamp(as_of))
        sql += " ORDER BY is_red_line DESC, deadline_at ASC"
        return [action_row_to_dto(r) for r in self.db.fetchall(sql, params)]
