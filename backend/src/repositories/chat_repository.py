"""Sohbet Geçmişi (`ChatMessageDTO`) veri erişim katmanı."""
from __future__ import annotations

from typing import Any

from src.db.connection import dumps
from src.db.models.communication import chat_row_to_dto
from src.dto.communication import ChatMessageDTO
from src.repositories.base import BaseRepository, new_id, now_iso


class ChatRepository(BaseRepository):
    def add(
        self,
        *,
        user_id: str,
        role: str,
        content: str,
        citations: list[dict[str, Any]] | None = None,
        pending_clarification: dict[str, Any] | None = None,
    ) -> ChatMessageDTO:
        cid = new_id("cht")
        ts = now_iso()
        self.db.execute(
            """
            INSERT INTO chat_messages (id, user_id, role, content, citations_json, pending_clarification_json, created_at)
            VALUES (?,?,?,?,?,?,?)
            """,
            (
                cid,
                user_id,
                role,
                content,
                dumps(citations or []),
                dumps(pending_clarification) if pending_clarification else None,
                ts,
            ),
        )
        return ChatMessageDTO(
            id=cid,
            user_id=user_id,
            role=role,
            content=content,
            citations=citations or [],
            pending_clarification=pending_clarification,
            created_at=ts,
        )

    def list(self, user_id: str, *, limit: int = 30) -> list[ChatMessageDTO]:
        rows = self.db.fetchall(
            "SELECT * FROM chat_messages WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        )
        return [chat_row_to_dto(r) for r in reversed(rows)]
