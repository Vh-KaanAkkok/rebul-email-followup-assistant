"""Brifing, SLA taraması ve Ana Ekran (Dashboard) şemaları."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel

from src.schemas.auth import UserSummary
from src.schemas.cases import CaseResponse
from src.schemas.notes import CounterpartyNoteResponse


class BriefingGenerateRequest(BaseModel):
    period: Literal["MORNING", "NOON", "EVENING"] = "MORNING"
    as_of: str | None = None


class BriefingContentResponse(BaseModel):
    period: str
    period_label: str
    as_of: str
    headline: str
    urgent_risks: list[dict[str, Any]]
    expected_from_me: list[dict[str, Any]]
    waiting_on_others: list[dict[str, Any]]
    completed_today: list[dict[str, Any]]
    tomorrow_priorities: list[dict[str, Any]]
    aging_forgotten: list[dict[str, Any]]


class BriefingResponse(BaseModel):
    id: str | None = None
    user_id: str
    period: str
    as_of: str
    content: BriefingContentResponse
    created_at: str | None = None


class SlaRunResponse(BaseModel):
    as_of: str
    updated_actions: int
    alerts_triggered: int
    dormant_cases: int


class DashboardDailyBriefingBlock(BaseModel):
    period: str
    period_label: str
    headline: str
    expected_from_me: list[dict[str, Any]]


class DashboardBlocksResponse(BaseModel):
    urgent_risks: list[dict[str, Any]]
    waiting_on_others: list[dict[str, Any]]
    completed_today: list[dict[str, Any]]
    daily_briefing: DashboardDailyBriefingBlock
    tomorrow_priorities: list[dict[str, Any]]
    aging_forgotten: list[dict[str, Any]]


class DashboardResponse(BaseModel):
    as_of: str
    user: UserSummary
    blocks: DashboardBlocksResponse
    cases: list[CaseResponse]
    counterparty_notes: list[CounterpartyNoteResponse]
    briefing_history: list[BriefingResponse]
    checkpoints: list[dict[str, str]]
