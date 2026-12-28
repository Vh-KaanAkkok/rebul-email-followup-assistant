"""Kişisel Muhatap Notu ve Geri Bildirim DTO'ları."""
from __future__ import annotations

from src.dto.base import BaseDTO


class CounterpartyNoteDTO(BaseDTO):
    id: str
    user_id: str
    account_key: str
    contact_email: str | None = None
    category: str = "SENSITIVITY"
    insight_text: str
    source_message_id: str | None = None
    source_date: str | None = None
    source_quote: str | None = None
    user_verified: bool = False
    dismissed: bool = False
    created_at: str = ""
    updated_at: str = ""


class FeedbackEventDTO(BaseDTO):
    id: str
    user_id: str
    target_type: str
    target_id: str
    feedback_kind: str
    comment: str | None = None
    created_at: str = ""
