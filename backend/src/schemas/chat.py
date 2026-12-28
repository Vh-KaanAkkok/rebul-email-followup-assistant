"""Sohbet ve E-posta Dışı Kapanış şemaları."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str
    case_id: str | None = None
    as_of: str | None = None
    confirm_action_id: str | None = None


class ChatCitation(BaseModel):
    message_id: str
    case_id: str
    quote: str = ""


class ChatMessageResponse(BaseModel):
    id: str
    user_id: str
    role: str
    content: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    pending_clarification: dict[str, Any] | None = None
    created_at: str


class ChatHistoryResponse(BaseModel):
    messages: list[ChatMessageResponse]


class ChatReplyResponse(BaseModel):
    reply: ChatMessageResponse
