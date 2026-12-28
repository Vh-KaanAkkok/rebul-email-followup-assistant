"""Veritabanı tablo modelleri ve satır-DTO dönüştürücüleri (`src/db/models/`)."""
from src.db.models.case import (
    ACTION_ITEMS_INDEX_DDL,
    ACTION_ITEMS_TABLE_DDL,
    CASE_MESSAGES_TABLE_DDL,
    CASES_INDEX_DDL,
    CASES_TABLE_DDL,
    action_row_to_dto,
    case_row_to_dto,
)
from src.db.models.communication import (
    ALERTS_INDEX_DDL,
    ALERTS_TABLE_DDL,
    BRIEFINGS_TABLE_DDL,
    CHAT_MESSAGES_TABLE_DDL,
    DRAFTS_TABLE_DDL,
    alert_row_to_dto,
    briefing_row_to_dto,
    chat_row_to_dto,
    draft_row_to_dto,
)
from src.db.models.memory import (
    COUNTERPARTY_NOTES_INDEX_DDL,
    COUNTERPARTY_NOTES_TABLE_DDL,
    FEEDBACK_EVENTS_TABLE_DDL,
    feedback_row_to_dto,
    note_row_to_dto,
)
from src.db.models.message import (
    ATTACHMENTS_TABLE_DDL,
    MESSAGES_INDEX_DDL,
    MESSAGES_TABLE_DDL,
    attachment_row_to_dto,
    message_row_to_dto,
)
from src.db.models.user import (
    USER_PROFILES_TABLE_DDL,
    USERS_TABLE_DDL,
    profile_row_to_dto,
    user_row_to_dto,
)

ALL_SCHEMA_STATEMENTS: tuple[str, ...] = (
    USERS_TABLE_DDL,
    USER_PROFILES_TABLE_DDL,
    MESSAGES_TABLE_DDL,
    ATTACHMENTS_TABLE_DDL,
    CASES_TABLE_DDL,
    CASE_MESSAGES_TABLE_DDL,
    ACTION_ITEMS_TABLE_DDL,
    COUNTERPARTY_NOTES_TABLE_DDL,
    DRAFTS_TABLE_DDL,
    ALERTS_TABLE_DDL,
    BRIEFINGS_TABLE_DDL,
    FEEDBACK_EVENTS_TABLE_DDL,
    CHAT_MESSAGES_TABLE_DDL,
    MESSAGES_INDEX_DDL,
    CASES_INDEX_DDL,
    ACTION_ITEMS_INDEX_DDL,
    COUNTERPARTY_NOTES_INDEX_DDL,
    ALERTS_INDEX_DDL,
)

__all__ = [
    "ALL_SCHEMA_STATEMENTS",
    "action_row_to_dto",
    "alert_row_to_dto",
    "attachment_row_to_dto",
    "briefing_row_to_dto",
    "case_row_to_dto",
    "chat_row_to_dto",
    "draft_row_to_dto",
    "feedback_row_to_dto",
    "message_row_to_dto",
    "note_row_to_dto",
    "profile_row_to_dto",
    "user_row_to_dto",
]
