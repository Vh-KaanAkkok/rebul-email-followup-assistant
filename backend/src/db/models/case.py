"""`cases`, `case_messages` ve `action_items` veritabanı tablo modelleri."""
from __future__ import annotations

import json
from typing import Any

from src.dto.case import ActionItemDTO, CaseDTO

CASES_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    account_key TEXT NOT NULL,
    account_display TEXT NOT NULL,
    counterparty_type TEXT NOT NULL DEFAULT 'EXTERNAL_CUSTOMER',
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    extracted_codes_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    priority_score INTEGER NOT NULL DEFAULT 50,
    urgency TEXT NOT NULL DEFAULT 'NORMAL',
    priority_reasons_json TEXT NOT NULL DEFAULT '[]',
    has_manual_check_warning INTEGER NOT NULL DEFAULT 0,
    manual_check_note TEXT,
    last_activity_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    closed_reason TEXT
)
"""

CASE_MESSAGES_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS case_messages (
    case_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    link_reason TEXT NOT NULL DEFAULT '',
    linked_at TEXT NOT NULL,
    PRIMARY KEY (case_id, message_id)
)
"""

ACTION_ITEMS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS action_items (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    source_message_id TEXT NOT NULL,
    source_quote TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL,
    action_type TEXT NOT NULL DEFAULT 'GENERAL',
    ball_in_court TEXT NOT NULL DEFAULT 'ME',
    waiting_on TEXT NOT NULL DEFAULT '',
    urgency TEXT NOT NULL DEFAULT 'NORMAL',
    is_red_line INTEGER NOT NULL DEFAULT 0,
    start_at TEXT NOT NULL,
    deadline_at TEXT NOT NULL,
    deadline_source TEXT NOT NULL DEFAULT 'DEFAULT_SLA',
    state TEXT NOT NULL DEFAULT 'OPEN',
    checkpoint_stage INTEGER NOT NULL DEFAULT 0,
    next_check_at TEXT,
    last_notified_at TEXT,
    closed_at TEXT,
    closed_reason TEXT,
    created_at TEXT NOT NULL
)
"""

CASES_INDEX_DDL = "CREATE INDEX IF NOT EXISTS idx_cases_user_status ON cases(user_id, status)"
ACTION_ITEMS_INDEX_DDL = "CREATE INDEX IF NOT EXISTS idx_actions_user_state ON action_items(user_id, state)"


def _loads(val: str | None, default: Any) -> Any:
    if not val:
        return default
    try:
        return json.loads(val)
    except Exception:
        return default


def case_row_to_dto(row: dict[str, Any]) -> CaseDTO:
    return CaseDTO(
        id=row["id"],
        user_id=row["user_id"],
        account_key=row["account_key"],
        account_display=row["account_display"],
        counterparty_type=row["counterparty_type"],
        title=row["title"],
        summary=row["summary"],
        extracted_codes=_loads(row.get("extracted_codes_json"), []),
        status=row["status"],
        priority_score=int(row["priority_score"]),
        urgency=row["urgency"],
        priority_reasons=_loads(row.get("priority_reasons_json"), []),
        has_manual_check_warning=bool(row["has_manual_check_warning"]),
        manual_check_note=row.get("manual_check_note"),
        last_activity_at=row["last_activity_at"],
        created_at=row["created_at"],
        closed_reason=row.get("closed_reason"),
    )


def action_row_to_dto(row: dict[str, Any]) -> ActionItemDTO:
    return ActionItemDTO(
        id=row["id"],
        user_id=row["user_id"],
        case_id=row["case_id"],
        source_message_id=row["source_message_id"],
        source_quote=row["source_quote"],
        description=row["description"],
        action_type=row["action_type"],
        ball_in_court=row["ball_in_court"],
        waiting_on=row["waiting_on"],
        urgency=row["urgency"],
        is_red_line=bool(row["is_red_line"]),
        start_at=row["start_at"],
        deadline_at=row["deadline_at"],
        deadline_source=row["deadline_source"],
        state=row["state"],
        checkpoint_stage=int(row["checkpoint_stage"]),
        next_check_at=row.get("next_check_at"),
        last_notified_at=row.get("last_notified_at"),
        closed_at=row.get("closed_at"),
        closed_reason=row.get("closed_reason"),
        created_at=row["created_at"],
    )
