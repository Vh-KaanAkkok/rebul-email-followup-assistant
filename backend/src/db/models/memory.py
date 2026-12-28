"""`counterparty_notes` ve `feedback_events` veritabanı tablo modelleri."""
from __future__ import annotations

from typing import Any

from src.dto.memory import CounterpartyNoteDTO, FeedbackEventDTO

COUNTERPARTY_NOTES_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS counterparty_notes (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    account_key TEXT NOT NULL,
    contact_email TEXT,
    category TEXT NOT NULL DEFAULT 'SENSITIVITY',
    insight_text TEXT NOT NULL,
    source_message_id TEXT,
    source_date TEXT,
    source_quote TEXT,
    user_verified INTEGER NOT NULL DEFAULT 0,
    dismissed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""

FEEDBACK_EVENTS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS feedback_events (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    feedback_kind TEXT NOT NULL,
    comment TEXT,
    created_at TEXT NOT NULL
)
"""

COUNTERPARTY_NOTES_INDEX_DDL = "CREATE INDEX IF NOT EXISTS idx_notes_user_account ON counterparty_notes(user_id, account_key)"


def note_row_to_dto(row: dict[str, Any]) -> CounterpartyNoteDTO:
    return CounterpartyNoteDTO(
        id=row["id"],
        user_id=row["user_id"],
        account_key=row["account_key"],
        contact_email=row.get("contact_email"),
        category=row["category"],
        insight_text=row["insight_text"],
        source_message_id=row.get("source_message_id"),
        source_date=row.get("source_date"),
        source_quote=row.get("source_quote"),
        user_verified=bool(row["user_verified"]),
        dismissed=bool(row["dismissed"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def feedback_row_to_dto(row: dict[str, Any]) -> FeedbackEventDTO:
    return FeedbackEventDTO(
        id=row["id"],
        user_id=row["user_id"],
        target_type=row["target_type"],
        target_id=row["target_id"],
        feedback_kind=row["feedback_kind"],
        comment=row.get("comment"),
        created_at=row["created_at"],
    )
