from __future__ import annotations

from typing import Literal

from pydantic import Field

from src.dto.base import BaseDTO


class CaseDTO(BaseDTO):
    id: str
    user_id: str
    account_key: str
    account_display: str
    counterparty_type: Literal["EXTERNAL_CUSTOMER", "EXTERNAL_VENDOR", "INTERNAL"] = "EXTERNAL_CUSTOMER"
    title: str
    summary: str = ""
    extracted_codes: list[str] = Field(default_factory=list)
    status: Literal["ACTIVE", "DORMANT", "CLOSED"] = "ACTIVE"
    priority_score: int = 50
    urgency: Literal["CRITICAL", "HIGH", "NORMAL", "LOW"] = "NORMAL"
    priority_reasons: list[str] = Field(default_factory=list)
    has_manual_check_warning: bool = False
    manual_check_note: str | None = None
    last_activity_at: str
    created_at: str = ""
    closed_reason: str | None = None


class ActionItemDTO(BaseDTO):
    id: str
    user_id: str
    case_id: str
    source_message_id: str
    source_quote: str = ""
    description: str
    action_type: str = "GENERAL"
    ball_in_court: str = "ME"
    waiting_on: str = ""
    urgency: str = "NORMAL"
    is_red_line: bool = False
    start_at: str
    deadline_at: str
    deadline_source: str = "DEFAULT_SLA"
    state: str = "OPEN"
    checkpoint_stage: int = 0
    next_check_at: str | None = None
    last_notified_at: str | None = None
    closed_at: str | None = None
    closed_reason: str | None = None
    created_at: str = ""
