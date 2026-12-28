"""Doğal Dil Sohbet ve E-posta Dışı Durum Güncelleme uç noktaları (UC-20, UC-21)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from src.api.deps import get_current_user, get_db_connection
from src.db.connection import DBConnection
from src.repositories.chat_repository import ChatRepository
from src.schemas.chat import ChatHistoryResponse, ChatReplyResponse, ChatRequest
from src.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/history", response_model=ChatHistoryResponse)
def chat_history(
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    return {"messages": ChatRepository(db).list(user["id"])}


@router.post("", response_model=ChatReplyResponse)
async def chat(
    req: ChatRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    reply = await ChatService(db).handle_message(
        user["id"],
        message=req.message,
        case_id=req.case_id,
        as_of=req.as_of,
        confirm_action_id=req.confirm_action_id,
    )
    return {"reply": reply}
