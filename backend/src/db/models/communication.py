"""`drafts`, `alerts`, `briefings` ve `chat_messages` veritabanı tablo modelleri."""
from __future__ import annotations

import json
from typing import Any

from src.dto.communication import AlertDTO, BriefingDTO, ChatMessageDTO, DraftDTO

DRAFTS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS drafts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    action_item_id TEXT,
    draft_kind TEXT NOT NULL DEFAULT 'CUSTOMER_REPLY',
    recipient_email TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'tr',
    rationale_text TEXT NOT NULL DEFAULT '',
    rationale_source_message_id TEXT,
    status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""

ALERTS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    action_item_id TEXT,
    source_message_id TEXT NOT NULL,
    source_quote TEXT NOT NULL DEFAULT '',
    alert_kind TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'HIGH',
    title TEXT NOT NULL,
    reason TEXT NOT NULL,
    is_red_line INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL
)
"""

BRIEFINGS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS briefings (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    period TEXT NOT NULL,
    as_of TEXT NOT NULL,
    content_json TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""

CHAT_MESSAGES_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    citations_json TEXT NOT NULL DEFAULT '[]',
    pending_clarification_json TEXT,
    created_at TEXT NOT NULL
)
"""

ALERTS_INDEX_DDL = "CREATE INDEX IF NOT EXISTS idx_alerts_user_status ON alerts(user_id, status)"


def _loads(val: str | None, default: Any) -> Any:
    if not val:
        return default
    try:
        return json.loads(val)
    except Exception:
        return default


def alert_row_to_dto(row: dict[str, Any]) -> AlertDTO:
    return AlertDTO(
        id=row["id"],
        user_id=row["user_id"],
        case_id=row["case_id"],
        action_item_id=row.get("action_item_id"),
        source_message_id=row["source_message_id"],
        source_quote=row["source_quote"],
        alert_kind=row["alert_kind"],
        severity=row["severity"],
        title=row["title"],
        reason=row["reason"],
        is_red_line=bool(row["is_red_line"]),
        status=row["status"],
        created_at=row["created_at"],
    )


def draft_row_to_dto(row: dict[str, Any]) -> DraftDTO:
    return DraftDTO(
        id=row["id"],
        user_id=row["user_id"],
        case_id=row["case_id"],
        action_item_id=row.get("action_item_id"),
        draft_kind=row["draft_kind"],
        recipient_email=row["recipient_email"],
        subject=row["subject"],
        body=row["body"],
        language=row["language"],
        rationale_text=row["rationale_text"],
        rationale_source_message_id=row.get("rationale_source_message_id"),
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def briefing_row_to_dto(row: dict[str, Any]) -> BriefingDTO:
    return BriefingDTO(
        id=row["id"],
        user_id=row["user_id"],
        period=row["period"],
        as_of=row["as_of"],
        content=_loads(row.get("content_json"), {}),
        created_at=row["created_at"],
    )


def chat_row_to_dto(row: dict[str, Any]) -> ChatMessageDTO:
    return ChatMessageDTO(
        id=row["id"],
        user_id=row["user_id"],
        role=row["role"],
        content=row["content"],
        citations=_loads(row.get("citations_json"), []),
        pending_clarification=_loads(row.get("pending_clarification_json"), None),
        created_at=row["created_at"],
    )
