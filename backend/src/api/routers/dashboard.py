"""Ana ekran (Dashboard) birleşik görünüm uç noktası (UC-22)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query

from src.api.deps import get_current_user, get_repo
from src.repositories import Repository
from src.schemas.briefings import DashboardResponse
from src.services.briefing_service import BriefingService
from src.services.demo_seed import REPLAY_CHECKPOINTS

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardResponse)
def dashboard(
    as_of: str | None = Query(default=None),
    period: str = Query(default="MORNING"),
    user: dict[str, Any] = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> dict[str, Any]:
    uid = user["id"]
    now_str = as_of or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    brf = BriefingService(repo).generate_briefing(uid, period=period, as_of=now_str, save=False)["content"]
    return {
        "as_of": now_str,
        "user": {
            "id": uid,
            "email": user["email"],
            "full_name": user["full_name"],
            "role_profile": user["role_profile"],
        },
        "blocks": {
            "urgent_risks": brf["urgent_risks"],
            "waiting_on_others": brf["waiting_on_others"],
            "completed_today": brf["completed_today"],
            "daily_briefing": {
                "period": brf["period"],
                "period_label": brf["period_label"],
                "headline": brf["headline"],
                "expected_from_me": brf["expected_from_me"],
            },
            "tomorrow_priorities": brf["tomorrow_priorities"],
            "aging_forgotten": brf["aging_forgotten"],
        },
        "cases": repo.list_cases(uid, as_of=now_str),
        "counterparty_notes": repo.list_counterparty_notes(uid, as_of=now_str),
        "briefing_history": repo.list_briefings(uid, limit=6),
        "checkpoints": REPLAY_CHECKPOINTS,
    }
