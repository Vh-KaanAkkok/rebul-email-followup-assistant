"""İnsan Onaylı (HITL) Taslak uç noktaları (ADR-0004 / UC-24)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from src.api.deps import get_current_user, get_db_connection
from src.core.exceptions import NotFoundError
from src.db.connection import DBConnection
from src.repositories.draft_repository import DraftRepository
from src.schemas.drafts import (
    DraftGenerateRequest,
    DraftGenerateResponse,
    DraftSingleResponse,
    DraftUpdateRequest,
)
from src.services.draft_service import DraftService

router = APIRouter(prefix="/drafts", tags=["drafts"])


@router.post("/generate", response_model=DraftGenerateResponse)
async def generate_draft(
    req: DraftGenerateRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    try:
        draft = await DraftService(db).generate_draft(
            user["id"],
            case_id=req.case_id,
            action_item_id=req.action_item_id,
            draft_kind=req.draft_kind,
            extra_instruction=req.extra_instruction,
        )
    except ValueError as exc:
        raise NotFoundError(str(exc), context={"case_id": req.case_id}) from exc
    return {"draft": draft, "auto_sent": False}


@router.patch("/{draft_id}", response_model=DraftSingleResponse)
def update_draft(
    draft_id: str,
    req: DraftUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    updated = DraftRepository(db).update(user["id"], draft_id, req.model_dump(exclude_none=True))
    if not updated:
        raise NotFoundError("Taslak bulunamadı.", context={"draft_id": draft_id})
    return {"draft": updated}
