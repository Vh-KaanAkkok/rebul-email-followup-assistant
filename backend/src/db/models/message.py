"""`messages` ve `attachments` veritabanı tablo modelleri."""
from __future__ import annotations

import json
from typing import Any

from src.dto.message import AttachmentDTO, MessageDTO

MESSAGES_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    internet_message_id TEXT NOT NULL,
    conversation_id TEXT,
    in_reply_to TEXT,
    folder TEXT NOT NULL DEFAULT 'Inbox',
    direction TEXT NOT NULL,
    recipient_role TEXT NOT NULL DEFAULT 'TO',
    sender TEXT NOT NULL,
    sender_email TEXT NOT NULL,
    to_recipients_json TEXT NOT NULL DEFAULT '[]',
    cc_recipients_json TEXT NOT NULL DEFAULT '[]',
    subject TEXT NOT NULL,
    body_clean TEXT NOT NULL,
    body_raw TEXT NOT NULL,
    body_html TEXT,
    signature_text TEXT,
    sent_at TEXT NOT NULL,
    web_link TEXT,
    counterparty_type TEXT NOT NULL DEFAULT 'INTERNAL',
    account_key TEXT NOT NULL DEFAULT '',
    is_ooo INTEGER NOT NULL DEFAULT 0,
    is_newsletter INTEGER NOT NULL DEFAULT 0,
    external_links_json TEXT NOT NULL DEFAULT '[]',
    manual_check_warning TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, internet_message_id)
)
"""

ATTACHMENTS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS attachments (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    file_name TEXT NOT NULL,
    file_type TEXT NOT NULL,
    mime_type TEXT,
    storage_path TEXT,
    sha256_hash TEXT NOT NULL,
    byte_size INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'PROCESSED',
    ocr_used INTEGER NOT NULL DEFAULT 0,
    ocr_confidence REAL,
    extracted_text TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
)
"""

MESSAGES_INDEX_DDL = "CREATE INDEX IF NOT EXISTS idx_messages_user_sent ON messages(user_id, sent_at)"


def _loads(val: str | None, default: Any) -> Any:
    if not val:
        return default
    try:
        return json.loads(val)
    except Exception:
        return default


def message_row_to_dto(row: dict[str, Any], attachments: list[AttachmentDTO] | None = None) -> MessageDTO:
    return MessageDTO(
        id=row["id"],
        user_id=row["user_id"],
        internet_message_id=row["internet_message_id"],
        conversation_id=row.get("conversation_id"),
        in_reply_to=row.get("in_reply_to"),
        folder=row["folder"],
        direction=row["direction"],
        recipient_role=row["recipient_role"],
        sender=row["sender"],
        sender_email=row["sender_email"],
        to_recipients=_loads(row.get("to_recipients_json"), []),
        cc_recipients=_loads(row.get("cc_recipients_json"), []),
        subject=row["subject"],
        body_clean=row["body_clean"],
        body_raw=row["body_raw"],
        body_html=row.get("body_html"),
        signature_text=row.get("signature_text"),
        sent_at=row["sent_at"],
        web_link=row.get("web_link"),
        counterparty_type=row["counterparty_type"],
        account_key=row["account_key"],
        is_ooo=bool(row["is_ooo"]),
        is_newsletter=bool(row["is_newsletter"]),
        external_links=_loads(row.get("external_links_json"), []),
        manual_check_warning=row.get("manual_check_warning"),
        created_at=row["created_at"],
        link_reason=row.get("link_reason", ""),
        attachments=attachments or [],
    )


def attachment_row_to_dto(row: dict[str, Any]) -> AttachmentDTO:
    return AttachmentDTO(
        id=row["id"],
        user_id=row["user_id"],
        message_id=row["message_id"],
        file_name=row["file_name"],
        file_type=row["file_type"],
        mime_type=row.get("mime_type"),
        storage_path=row.get("storage_path"),
        sha256_hash=row["sha256_hash"],
        byte_size=int(row["byte_size"]),
        status=row["status"],
        ocr_used=bool(row["ocr_used"]),
        ocr_confidence=row.get("ocr_confidence"),
        extracted_text=row.get("extracted_text"),
        metadata=_loads(row.get("metadata_json"), {}),
        created_at=row["created_at"],
    )
