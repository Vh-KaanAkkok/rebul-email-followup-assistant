"""İş Vakası (Case), Aksiyon Maddesi (Action Item), E-posta ve Uyarı şemaları."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

from src.schemas.drafts import DraftResponse
from src.schemas.notes import CounterpartyNoteResponse


class AttachmentResponse(BaseModel):
    id: str
    user_id: str
    message_id: str
    file_name: str
    file_type: str
    mime_type: str | None = None
    storage_path: str | None = None
    sha256_hash: str
    byte_size: int
    status: Literal["PROCESSED", "SKIPPED", "FAILED", "MANUAL_CHECK"]
    ocr_used: bool
    ocr_confidence: float | None = None
    extracted_text: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class MessageResponse(BaseModel):
    id: str
    user_id: str
    internet_message_id: str
    conversation_id: str | None = None
    in_reply_to: str | None = None
    folder: str
    direction: Literal["INBOUND", "OUTBOUND"]
    recipient_role: Literal["SENDER", "TO", "CC"]
    sender: str
    sender_email: str
    to_recipients: list[str]
    cc_recipients: list[str]
    subject: str
    body_clean: str
    body_raw: str
    body_html: str | None = None
    signature_text: str | None = None
    sent_at: str
    web_link: str | None = None
    counterparty_type: Literal["EXTERNAL_CUSTOMER", "EXTERNAL_VENDOR", "INTERNAL"]
    account_key: str
    is_ooo: bool
    is_newsletter: bool
    external_links: list[str]
    manual_check_warning: str | None = None
    created_at: str
    link_reason: str = ""
    attachments: list[AttachmentResponse] = Field(default_factory=list)


class MessageDetailResponse(BaseModel):
    message: MessageResponse


class ActionItemResponse(BaseModel):
    id: str
    user_id: str
    case_id: str
    source_message_id: str
    source_quote: str
    description: str
    action_type: Literal["CUSTOMER_REQUEST", "DATA_REQUEST", "INTERNAL_FOLLOWUP", "APPROVAL", "COMMITMENT", "GENERAL"]
    ball_in_court: Literal["ME", "INTERNAL", "EXTERNAL"]
    waiting_on: str
    urgency: Literal["CRITICAL", "HIGH", "NORMAL", "LOW"]
    is_red_line: bool
    start_at: str
    deadline_at: str
    deadline_source: Literal["DEFAULT_SLA", "EXPLICIT"]
    state: Literal["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER", "CLOSED"]
    checkpoint_stage: int
    next_check_at: str | None = None
    last_notified_at: str | None = None
    closed_at: str | None = None
    closed_reason: str | None = None
    created_at: str


class ActionStatusUpdate(BaseModel):
    state: Literal["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER", "CLOSED"]
    closed_reason: str | None = None
    new_deadline_at: str | None = None


class ActionUpdateResponse(BaseModel):
    action: ActionItemResponse


class AlertResponse(BaseModel):
    id: str
    user_id: str
    case_id: str
    action_item_id: str | None = None
    source_message_id: str
    source_quote: str
    alert_kind: Literal[
        "INFO_RISK",
        "DISSATISFACTION_RISK",
        "SAME_DAY_DATA_REQUEST",
        "VIP_PRIORITY",
        "PRODUCTION_DELAY_RISK",
        "COMMITMENT_DUE",
        "ACTION_DUE",
        "URGENT_ACTION",
        "SLA_BREACHED"
    ]
    severity: Literal["CRITICAL", "HIGH"]
    title: str
    reason: str
    is_red_line: bool
    status: Literal["ACTIVE", "RESOLVED", "DISMISSED"]
    created_at: str


class CaseResponse(BaseModel):
    id: str
    user_id: str
    account_key: str
    account_display: str
    counterparty_type: Literal["EXTERNAL_CUSTOMER", "EXTERNAL_VENDOR", "INTERNAL"]
    title: str
    summary: str
    extracted_codes: list[str]
    status: Literal["ACTIVE", "DORMANT", "CLOSED"]
    priority_score: int
    urgency: Literal["CRITICAL", "HIGH", "NORMAL", "LOW"]
    priority_reasons: list[str]
    has_manual_check_warning: bool
    manual_check_note: str | None = None
    last_activity_at: str
    created_at: str
    closed_reason: str | None = None


class CaseListResponse(BaseModel):
    cases: list[CaseResponse]


class CaseStatusUpdate(BaseModel):
    status: Literal["ACTIVE", "DORMANT", "CLOSED"]
    reason: str | None = None


class CaseUpdateResponse(BaseModel):
    case: CaseResponse


class PastInteractionResponse(BaseModel):
    message_id: str
    sent_at: str
    direction: Literal["INBOUND", "OUTBOUND"]
    sender: str
    subject: str
    excerpt: str


class CaseDetailResponse(BaseModel):
    case: CaseResponse
    messages: list[MessageResponse]
    actions: list[ActionItemResponse]
    counterparty_notes: list[CounterpartyNoteResponse]
    past_interactions: list[PastInteractionResponse]
    drafts: list[DraftResponse]
    alerts: list[AlertResponse]
