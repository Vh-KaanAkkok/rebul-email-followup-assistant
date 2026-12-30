"""İnsan Onaylı (HITL) Taslak şemaları."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel


class DraftGenerateRequest(BaseModel):
    case_id: str
    action_item_id: str | None = None
    draft_kind: Literal["QUICK_ACK", "CUSTOMER_REPLY", "INTERNAL_REMINDER"] = "CUSTOMER_REPLY"
    extra_instruction: str | None = None


class DraftUpdateRequest(BaseModel):
    subject: str | None = None
    body: str | None = None
    status: Literal["PENDING", "APPROVED_COPIED", "DISMISSED"] | None = None


class DraftResponse(BaseModel):
    id: str
    user_id: str
    case_id: str
    action_item_id: str | None = None
    draft_kind: Literal["QUICK_ACK", "CUSTOMER_REPLY", "INTERNAL_REMINDER"]
    recipient_email: str
    subject: str
    body: str
    language: str
    rationale_text: str
    rationale_source_message_id: str | None = None
    status: str
    created_at: str
    updated_at: str


class DraftGenerateResponse(BaseModel):
    draft: DraftResponse
    auto_sent: bool = False


class DraftSingleResponse(BaseModel):
    draft: DraftResponse
