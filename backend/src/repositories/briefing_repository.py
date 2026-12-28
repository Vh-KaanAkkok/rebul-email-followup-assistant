"""Periyodik Brifing (`BriefingDTO`) veri erişim katmanı."""
from __future__ import annotations

from typing import Any

from src.db.connection import dumps
from src.db.models.communication import briefing_row_to_dto
from src.dto.communication import BriefingDTO
from src.repositories.base import BaseRepository, new_id, now_iso


class BriefingRepository(BaseRepository):
    def save(self, *, user_id: str, period: str, as_of: str, content: dict[str, Any]) -> BriefingDTO:
        bid = new_id("brf")
        ts = now_iso()
        self.db.execute(
            "INSERT INTO briefings (id, user_id, period, as_of, content_json, created_at) VALUES (?,?,?,?,?,?)",
            (bid, user_id, period, as_of, dumps(content), ts),
        )
        return BriefingDTO(id=bid, user_id=user_id, period=period, as_of=as_of, content=content, created_at=ts)

    def list(self, user_id: str, *, limit: int = 10) -> list[BriefingDTO]:
        rows = self.db.fetchall(
            "SELECT * FROM briefings WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        )
        return [briefing_row_to_dto(r) for r in rows]
