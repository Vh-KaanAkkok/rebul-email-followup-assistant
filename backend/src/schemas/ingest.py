"""E-posta alım, Graph senkronizasyonu ve Soğuk Başlangıç (Onboarding) şemaları."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field

from src.schemas.briefings import SlaRunResponse


class AttachmentIn(BaseModel):
    filename: str
    content_type: str = "application/octet-stream"
    content_base64: str | None = None
    text_override: str | None = None
    is_inline: bool = False
    byte_size: int | None = None


class EmailIngestRequest(BaseModel):
    internet_message_id: str | None = None
    conversation_id: str | None = None
    in_reply_to: str | None = None
    folder: str = "Inbox"
    sender: str
    to_recipients: list[str] = Field(default_factory=list)
    cc_recipients: list[str] = Field(default_factory=list)
    subject: str
    body_text: str
    body_html: str | None = None
    sent_at: str
    web_link: str | None = None
    attachments: list[AttachmentIn] = Field(default_factory=list)


class BatchIngestRequest(BaseModel):
    emails: list[EmailIngestRequest]
    run_sla_as_of: str | None = None


class IngestSingleResponse(BaseModel):
    status: str
    analyzed_by: str | None = None
    reason: str | None = None
    internet_message_id: str | None = None
    message_id: str | None = None
    delegate: str | None = None
    case_ids: list[str] = Field(default_factory=list)
    action_ids: list[str] = Field(default_factory=list)
    alert_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class IngestBatchResponse(BaseModel):
    ingested: int
    results: list[IngestSingleResponse]
    sla: SlaRunResponse | None = None


class GraphSyncResponse(BaseModel):
    fetched: int
    results: list[IngestSingleResponse]


class OnboardingResponse(BaseModel):
    scanned_messages: int
    discovered_external_accounts: list[dict[str, Any]]
    discovered_internal_contacts: list[dict[str, Any]]
    suggested_vips: list[str]
    tone_samples_extracted: dict[str, int]
    active_cases_count: int
    forgotten_aging_count: int
    counterparty_notes_count: int
    sla_summary: SlaRunResponse
