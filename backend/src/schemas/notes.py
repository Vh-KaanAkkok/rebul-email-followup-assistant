"""Kişisel Muhatap Notları ve Geri Bildirim şemaları."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel


class CounterpartyNoteCreate(BaseModel):
    account_key: str
    contact_email: str | None = None
    category: Literal["SENSITIVITY", "POSITIVE_APPROACH", "KEY_FACT"] = "SENSITIVITY"
    insight_text: str
    source_message_id: str | None = None
    source_quote: str | None = None


class CounterpartyNoteUpdate(BaseModel):
    insight_text: str | None = None
    category: Literal["SENSITIVITY", "POSITIVE_APPROACH", "KEY_FACT"] | None = None
    user_verified: bool = True


class CounterpartyNoteResponse(BaseModel):
    id: str
    user_id: str
    account_key: str
    contact_email: str | None = None
    category: str
    insight_text: str
    source_message_id: str | None = None
    source_date: str | None = None
    source_quote: str | None = None
    user_verified: bool
    dismissed: bool
    created_at: str
    updated_at: str


class CounterpartyNoteListResponse(BaseModel):
    notes: list[CounterpartyNoteResponse]


class CounterpartyNoteSingleResponse(BaseModel):
    note: CounterpartyNoteResponse


class CounterpartyNoteDeleteResponse(BaseModel):
    ok: bool = True
    note: CounterpartyNoteResponse


class FeedbackCreateRequest(BaseModel):
    target_type: Literal["ALERT", "CASE", "ACTION_ITEM", "NOTE"]
    target_id: str
    feedback_kind: Literal["UNNECESSARY_ALERT", "MARK_URGENT", "WRONG_NOTE", "CONFIRMED_GOOD"]
    comment: str | None = None


class FeedbackResponse(BaseModel):
    feedback: Any
    rules_count: int
