"""Doğal Dil Sohbet ve E-posta Dışı Durum Güncelleme uç noktaları (UC-20, UC-21)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from src.api.deps import get_current_user, get_repo
from src.repositories import Repository
from src.schemas.chat import ChatHistoryResponse, ChatReplyResponse, ChatRequest
from src.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/history", response_model=ChatHistoryResponse)
def chat_history(
    user: dict[str, Any] = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> dict[str, Any]:
    return {"messages": repo.list_chat_messages(user["id"])}


@router.post("", response_model=ChatReplyResponse)
async def chat(
    req: ChatRequest,
    user: dict[str, Any] = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> dict[str, Any]:
    reply = await ChatService(repo).handle_message(
        user["id"],
        message=req.message,
        case_id=req.case_id,
        as_of=req.as_of,
        confirm_action_id=req.confirm_action_id,
    )
    return {"reply": reply}
