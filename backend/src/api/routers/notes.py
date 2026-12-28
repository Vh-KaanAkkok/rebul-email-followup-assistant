"""Kişisel Muhatap Notları ve Geri Bildirim uç noktaları (UC-23, UC-25)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query

from src.api.deps import get_current_user, get_db_connection
from src.core.exceptions import NotFoundError
from src.db.connection import DBConnection
from src.repositories.note_repository import NoteRepository
from src.schemas.notes import (
    CounterpartyNoteCreate,
    CounterpartyNoteDeleteResponse,
    CounterpartyNoteListResponse,
    CounterpartyNoteSingleResponse,
    CounterpartyNoteUpdate,
    FeedbackCreateRequest,
    FeedbackResponse,
)
from src.services.memory_service import MemoryService

router = APIRouter(tags=["notes-and-feedback"])


@router.get("/notes", response_model=CounterpartyNoteListResponse)
def list_notes(
    account_key: str | None = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    return {"notes": NoteRepository(db).list_notes(user["id"], account_key=account_key)}


@router.post("/notes", response_model=CounterpartyNoteSingleResponse)
def create_note(
    req: CounterpartyNoteCreate,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    note = NoteRepository(db).create_note(
        {
            "user_id": user["id"],
            "account_key": req.account_key,
            "contact_email": req.contact_email,
            "category": req.category,
            "insight_text": req.insight_text,
            "source_message_id": req.source_message_id,
            "source_date": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "source_quote": req.source_quote,
            "user_verified": True,
        }
    )
    return {"note": note}


@router.patch("/notes/{note_id}", response_model=CounterpartyNoteSingleResponse)
def update_note(
    note_id: str,
    req: CounterpartyNoteUpdate,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    updated = NoteRepository(db).update_note(user["id"], note_id, req.model_dump(exclude_none=True))
    if not updated:
        raise NotFoundError("Muhatap Notu bulunamadı.", context={"note_id": note_id})
    return {"note": updated}


@router.delete("/notes/{note_id}", response_model=CounterpartyNoteDeleteResponse)
def delete_note(
    note_id: str,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    updated = NoteRepository(db).update_note(user["id"], note_id, {"dismissed": True, "user_verified": True})
    if not updated:
        raise NotFoundError("Muhatap Notu bulunamadı.", context={"note_id": note_id})
    return {"ok": True, "note": updated}


@router.post("/feedback", response_model=FeedbackResponse)
def submit_feedback(
    req: FeedbackCreateRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    return MemoryService(db).apply_feedback(
        user["id"],
        target_type=req.target_type,
        target_id=req.target_id,
        feedback_kind=req.feedback_kind,
        comment=req.comment,
    )
