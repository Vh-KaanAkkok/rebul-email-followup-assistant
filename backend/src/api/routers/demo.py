"""Demo Kontrol Noktalı Tekrar Oynatma (Replay) ve Canlı Mail Enjeksiyon uç noktaları (UC-28)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends

from src.api.deps import get_current_user, get_db_connection
from src.core.exceptions import NotFoundError
from src.db.connection import DBConnection
from src.repositories.case_repository import CaseRepository
from src.repositories.message_repository import MessageRepository
from src.repositories.note_repository import NoteRepository
from src.repositories.user_repository import UserRepository
from src.schemas.demo import (
    LiveInjectPresetRequest,
    LiveInjectResponse,
    ReplayRequest,
    ReplayResponse,
)
from src.schemas.ingest import AttachmentIn, EmailIngestRequest
from src.services.briefing_service import BriefingService
from src.services.demo_seed import REPLAY_CHECKPOINTS, live_injection_preset
from src.services.draft_service import DraftService
from src.services.ingestion_service import IngestionService
from src.services.sla_engine import SLAEngine

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/replay", response_model=ReplayResponse)
async def replay_checkpoint(
    req: ReplayRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    uid = user["id"]
    target_as_of = req.as_of
    cp_meta = None
    if req.checkpoint_id:
        cp_meta = next((c for c in REPLAY_CHECKPOINTS if c["id"] == req.checkpoint_id), None)
        if not cp_meta:
            raise NotFoundError("Kontrol noktası bulunamadı.", context={"checkpoint_id": req.checkpoint_id})
        target_as_of = cp_meta["as_of"]
    if not target_as_of:
        target_as_of = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    messages = MessageRepository(db)
    users = UserRepository(db)
    hist_msgs = messages.list(uid, as_of=target_as_of, limit=1000)
    profile = users.get_profile(uid)

    mem_db = DBConnection("sqlite:///:memory:")
    mem_users = UserRepository(mem_db)
    mem_users.upsert_user(
        user_id=uid,
        email=user["email"],
        full_name=user["full_name"],
        role_profile=user["role_profile"],
        password_hash=user["password_hash"],
    )
    mem_users.update_profile(
        uid,
        {
            "vip_accounts": profile["vip_accounts"],
            "sla_data_request_hours": profile["sla_data_request_hours"],
            "sla_internal_followup_hours": profile["sla_internal_followup_hours"],
            "sla_vip_ack_hours": profile["sla_vip_ack_hours"],
            "exclude_folders": profile["exclude_folders"],
            "exclude_senders": profile["exclude_senders"],
        },
    )

    ing = IngestionService(mem_db)
    for m in hist_msgs:
        atts = messages.list_attachments(uid, m["id"])
        await ing.ingest_email(
            uid,
            EmailIngestRequest(
                internet_message_id=m["internet_message_id"],
                conversation_id=m["conversation_id"],
                in_reply_to=m["in_reply_to"],
                folder=m["folder"],
                sender=m["sender"],
                to_recipients=m["to_recipients"],
                cc_recipients=m["cc_recipients"],
                subject=m["subject"],
                body_text=m["body_raw"],
                body_html=m["body_html"],
                sent_at=m["sent_at"],
                web_link=m["web_link"],
                attachments=[
                    AttachmentIn(
                        filename=a["file_name"],
                        content_type=a["mime_type"] or "text/plain",
                        text_override=a["extracted_text"] or "",
                    )
                    for a in atts
                ],
            ),
        )

    sla_summary = SLAEngine(mem_db).evaluate_user(uid, as_of=target_as_of)
    brf = BriefingService(mem_db).generate_briefing(uid, period=req.period, as_of=target_as_of, save=False)["content"]
    return {
        "checkpoint": cp_meta,
        "as_of": target_as_of,
        "messages_visible": len(hist_msgs),
        "future_leakage_guaranteed_zero": True,
        "sla_summary": sla_summary,
        "briefing": brf,
        "cases": CaseRepository(mem_db).list(uid),
        "counterparty_notes": NoteRepository(mem_db).list_notes(uid),
    }


@router.post("/live-inject", response_model=LiveInjectResponse)
async def live_inject(
    req: LiveInjectPresetRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    uid = user["id"]
    now_str = req.as_of or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    mail = live_injection_preset(req.preset, now_str)
    res = await IngestionService(db).ingest_email(uid, mail)
    draft = None
    if res.get("case_ids"):
        kind = "CUSTOMER_REPLY" if req.preset in {"impatient_vip", "factory_delay"} else "QUICK_ACK"
        draft = await DraftService(db).generate_draft(uid, case_id=res["case_ids"][0], draft_kind=kind)
    return {"injected_mail": mail.model_dump(), "ingestion": res, "suggested_draft": draft}
