"""Periyodik Brifing ve Zamanlanmış SLA tarama uç noktaları (UC-15, UC-19, UC-27)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from src.api.deps import get_current_user, get_db_connection
from src.db.connection import DBConnection
from src.schemas.briefings import BriefingGenerateRequest, BriefingResponse, SlaRunResponse
from src.services.briefing_service import BriefingService
from src.services.sla_engine import SLAEngine

router = APIRouter(tags=["briefings-and-sla"])


@router.post("/briefings/generate", response_model=BriefingResponse)
def generate_briefing(
    req: BriefingGenerateRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    return BriefingService(db).generate_briefing(user["id"], period=req.period, as_of=req.as_of, save=True)


@router.post("/sla/run", response_model=SlaRunResponse)
def run_sla_check(
    as_of: str | None = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    return SLAEngine(db).evaluate_user(user["id"], as_of=as_of)
