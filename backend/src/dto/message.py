"""E-posta ve Ek Dosya DTO'ları."""
from __future__ import annotations

from typing import Any
from pydantic import Field

from src.dto.base import BaseDTO


class AttachmentDTO(BaseDTO):
    id: str
    user_id: str
    message_id: str
    file_name: str
    file_type: str
    mime_type: str | None = None
    storage_path: str | None = None
    sha256_hash: str
    byte_size: int = 0
    status: str = "PROCESSED"
    ocr_used: bool = False
    ocr_confidence: float | None = None
    extracted_text: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str = ""


class MessageDTO(BaseDTO):
    id: str
    user_id: str
    internet_message_id: str
    conversation_id: str | None = None
    in_reply_to: str | None = None
    folder: str = "Inbox"
    direction: str
    recipient_role: str = "TO"
    sender: str
    sender_email: str
    to_recipients: list[str] = Field(default_factory=list)
    cc_recipients: list[str] = Field(default_factory=list)
    subject: str
    body_clean: str
    body_raw: str
    body_html: str | None = None
    signature_text: str | None = None
    sent_at: str
    web_link: str | None = None
    counterparty_type: str = "INTERNAL"
    account_key: str = ""
    is_ooo: bool = False
    is_newsletter: bool = False
    external_links: list[str] = Field(default_factory=list)
    manual_check_warning: str | None = None
    created_at: str = ""
    link_reason: str = ""
    attachments: list[AttachmentDTO] = Field(default_factory=list)
