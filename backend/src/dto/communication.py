"""Uyarı (Alert), Taslak (Draft), Brifing (Briefing) ve Sohbet (Chat) DTO'ları."""
from __future__ import annotations

from typing import Any
from pydantic import Field

from src.dto.base import BaseDTO


class AlertDTO(BaseDTO):
    id: str
    user_id: str
    case_id: str
    action_item_id: str | None = None
    source_message_id: str
    source_quote: str = ""
    alert_kind: str
    severity: str = "HIGH"
    title: str
    reason: str
    is_red_line: bool = False
    status: str = "ACTIVE"
    created_at: str = ""


class DraftDTO(BaseDTO):
    id: str
    user_id: str
    case_id: str
    action_item_id: str | None = None
    draft_kind: str = "CUSTOMER_REPLY"
    recipient_email: str = ""
    subject: str
    body: str
    language: str = "tr"
    rationale_text: str = ""
    rationale_source_message_id: str | None = None
    status: str = "PENDING"
    created_at: str = ""
    updated_at: str = ""


class BriefingDTO(BaseDTO):
    id: str | None = None
    user_id: str
    period: str
    as_of: str
    content: dict[str, Any] = Field(default_factory=dict)
    created_at: str | None = None


class ChatMessageDTO(BaseDTO):
    id: str
    user_id: str
    role: str
    content: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    pending_clarification: dict[str, Any] | None = None
    created_at: str = ""
