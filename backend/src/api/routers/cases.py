"""İş Vakaları (Cases), Aksiyon Maddeleri (Action Items) ve Orijinal E-posta görüntüleme uç noktaları."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query

from src.api.deps import get_current_user, get_repo
from src.core.exceptions import NotFoundError
from src.repositories import Repository
from src.schemas.cases import (
    ActionStatusUpdate,
    ActionUpdateResponse,
    CaseDetailResponse,
    CaseListResponse,
    CaseStatusUpdate,
    CaseUpdateResponse,
    MessageDetailResponse,
)
from src.services.memory_service import MemoryService

router = APIRouter(tags=["cases"])


@router.get("/cases", response_model=CaseListResponse)
def list_cases(
    status: str | None = Query(default=None),
    as_of: str | None = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> dict[str, Any]:
    return {"cases": repo.list_cases(user["id"], status=status, as_of=as_of)}


@router.get("/cases/{case_id}", response_model=CaseDetailResponse)
def get_case_detail(
    case_id: str,
    as_of: str | None = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> dict[str, Any]:
    uid = user["id"]
    case = repo.get_case(uid, case_id)
    if not case:
        raise NotFoundError("İş Vakası bulunamadı.", context={"case_id": case_id})
    cp_ctx = MemoryService(repo).get_counterparty_context(uid, account_key=case["account_key"], as_of=as_of)
    return {
        "case": case,
        "messages": repo.list_case_messages(uid, case_id, as_of=as_of),
        "actions": repo.list_action_items(uid, case_id=case_id, as_of=as_of),
        "counterparty_notes": cp_ctx["notes"],
        "past_interactions": cp_ctx["past_interactions"],
        "drafts": repo.list_drafts(uid, case_id=case_id),
        "alerts": [a for a in repo.list_alerts(uid, status=None, as_of=as_of) if a["case_id"] == case_id],
    }


@router.patch("/cases/{case_id}", response_model=CaseUpdateResponse)
def update_case_status(
    case_id: str,
    req: CaseStatusUpdate,
    user: dict[str, Any] = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> dict[str, Any]:
    uid = user["id"]
    case = repo.get_case(uid, case_id)
    if not case:
        raise NotFoundError("İş Vakası bulunamadı.", context={"case_id": case_id})
    updated = repo.update_case(uid, case_id, {"status": req.status, "closed_reason": req.reason})
    if req.status == "CLOSED":
        now_s = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        for a in repo.list_action_items(uid, case_id=case_id, states=["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER"]):
            repo.update_action_item(
                uid, a["id"], {"state": "CLOSED", "closed_at": now_s, "closed_reason": req.reason or "Kullanıcı kapattı"}
            )
        repo.resolve_alerts_for_case(uid, case_id)
    return {"case": updated}


@router.patch("/actions/{action_id}", response_model=ActionUpdateResponse)
def update_action(
    action_id: str,
    req: ActionStatusUpdate,
    user: dict[str, Any] = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> dict[str, Any]:
    uid = user["id"]
    act = repo.get_action_item(uid, action_id)
    if not act:
        raise NotFoundError("Aksiyon Maddesi bulunamadı.", context={"action_id": action_id})
    patch: dict[str, Any] = {"state": req.state}
    if req.state == "CLOSED":
        patch["closed_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        patch["closed_reason"] = req.closed_reason or "Kullanıcı tarafından kapatıldı (e-posta dışı)"
        repo.resolve_alerts_for_action(uid, action_id)
    if req.new_deadline_at:
        patch["deadline_at"] = req.new_deadline_at
        patch["deadline_source"] = "EXPLICIT"
        patch["checkpoint_stage"] = 0
    return {"action": repo.update_action_item(uid, action_id, patch)}


@router.get("/messages/{message_id}", response_model=MessageDetailResponse)
def get_message_detail(
    message_id: str,
    user: dict[str, Any] = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> dict[str, Any]:
    msg = repo.get_message(user["id"], message_id)
    if not msg:
        raise NotFoundError("E-posta bulunamadı.", context={"message_id": message_id})
    return {"message": msg}
