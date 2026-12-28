"""Demo Kontrol Noktalı Tekrar Oynatma (Replay) ve Canlı Mail Enjeksiyon şemaları."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel

from src.schemas.briefings import BriefingContentResponse, SlaRunResponse
from src.schemas.cases import CaseResponse
from src.schemas.drafts import DraftResponse
from src.schemas.ingest import IngestSingleResponse
from src.schemas.notes import CounterpartyNoteResponse


class ReplayCheckpoint(BaseModel):
    id: str
    label: str
    as_of: str
    description: str


class ReplayRequest(BaseModel):
    checkpoint_id: str | None = None
    as_of: str | None = None
    period: Literal["MORNING", "NOON", "EVENING"] = "MORNING"


class ReplayResponse(BaseModel):
    checkpoint: ReplayCheckpoint | None = None
    as_of: str
    messages_visible: int
    future_leakage_guaranteed_zero: bool
    sla_summary: SlaRunResponse
    briefing: BriefingContentResponse
    cases: list[CaseResponse]
    counterparty_notes: list[CounterpartyNoteResponse]


class LiveInjectPresetRequest(BaseModel):
    preset: Literal["factory_delay", "impatient_vip", "same_day_cost", "interim_reply"]
    as_of: str | None = None


class LiveInjectResponse(BaseModel):
    injected_mail: dict[str, Any]
    ingestion: IngestSingleResponse
    suggested_draft: DraftResponse | None = None
