"""UC-19, UC-20, UC-21, UC-23, UC-24, UC-25, UC-27 testleri."""
from __future__ import annotations

from pathlib import Path

from src.schemas.ingest import EmailIngestRequest
from src.services.briefing_service import BriefingService
from src.services.chat_service import ChatService
from src.services.draft_service import DraftService
from src.services.ingestion_service import IngestionService
from src.services.memory_service import MemoryService
from tests.conftest import run


def test_uc19_uc27_consecutive_grounded_briefings(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    brf_svc = BriefingService(test_repo.db)
    uid = yasemin_user["id"]

    run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="b-1",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-4012 Urgent",
        body_text="We are still waiting for PO-4012 confirmed date.",
        sent_at="2026-12-26T08:00:00+00:00",
    )))

    # Sabah -> Öğle -> Akşam ardışık tutarlı brifingler
    for period, ts in [
        ("MORNING", "2026-12-26T08:30:00+00:00"),
        ("NOON", "2026-12-26T13:00:00+00:00"),
        ("EVENING", "2026-12-26T17:30:00+00:00"),
    ]:
        b = brf_svc.generate_briefing(uid, period=period, as_of=ts, save=True)
        urgents = b["content"]["urgent_risks"]
        assert len(urgents) >= 1
        # Zorunlu Grounding: her maddenin gerçek source_message_id'si olmalı
        for item in urgents:
            assert item["source_message_id"]
            assert test_repo.messages.get(uid, item["source_message_id"]) is not None

    assert len(test_repo.briefings.list(uid)) == 3


def test_briefing_uses_istanbul_calendar_day_for_completed_actions(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]
    result = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="timezone-completed",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-4012 delivery update",
        body_text="Please share the delivery update for PO-4012.",
        sent_at="2026-12-28T20:00:00+00:00",
    )))
    action_id = result["action_ids"][0]
    test_repo.actions.update(
        uid,
        action_id,
        {"state": "CLOSED", "closed_at": "2026-12-28T22:30:00+00:00"},
    )

    briefing = BriefingService(test_repo.db).generate_briefing(
        uid, as_of="2026-12-28T23:00:00+00:00", save=False
    )

    assert any(item["action_id"] == action_id for item in briefing["content"]["completed_today"])


def test_briefing_uses_istanbul_tomorrow_deadline_cutoff(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]
    result = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="timezone-tomorrow",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-4012 delivery update",
        body_text="Please share the delivery update for PO-4012.",
        sent_at="2026-12-28T20:00:00+00:00",
    )))
    action_id = result["action_ids"][0]
    test_repo.actions.update(uid, action_id, {"deadline_at": "2026-12-30T16:00:00+00:00"})

    briefing = BriefingService(test_repo.db).generate_briefing(
        uid, as_of="2026-12-28T23:00:00+00:00", save=False
    )

    assert any(item["action_id"] == action_id for item in briefing["content"]["tomorrow_priorities"])


def test_repository_as_of_offset_is_normalized_before_filtering(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]
    result = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="as-of-offset",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-4012 delivery update",
        body_text="Please share the delivery update for PO-4012.",
        sent_at="2026-12-29T00:30:00+00:00",
    )))

    visible_messages = test_repo.messages.list(uid, as_of="2026-12-29T01:00:00+03:00")

    assert all(message["id"] != result["message_id"] for message in visible_messages)


def test_uc20_uc21_chat_off_email_closure_ambiguity_and_qa(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    chat = ChatService(test_repo.db)
    brf_svc = BriefingService(test_repo.db)
    uid = yasemin_user["id"]

    r1 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="c-1",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-4012 Cap Test",
        body_text="Need cap test update for PO-4012.",
        sent_at="2026-12-26T08:00:00+00:00",
    )))
    r2 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="c-2",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-4099 New Bottle",
        body_text="Need quote for PO-4099 new bottle.",
        sent_at="2026-12-26T08:10:00+00:00",
    )))

    # UC-21: Kayıtsız soru -> halüsinasyon yapmaz
    r_none = run(chat.handle_message(uid, message="Loreal PO-99999 durumu nedir?", as_of="2026-12-26T10:00:00+00:00"))
    assert "kayıt bulunamadı" in r_none["content"].lower()

    # UC-21: Acil soru -> brifing ile tutarlı
    r_urg = run(chat.handle_message(uid, message="Bugün benden beklenen acil bir şey var mı?", as_of="2026-12-26T10:00:00+00:00"))
    assert len(r_urg["citations"]) >= 1

    # UC-20 Belirsizlik testi: 2 açık Zara vakası varken "Zara işi iptal oldu" -> yanlış işi kapatmamalı, netleştirme sormalı!
    r_amb = run(chat.handle_message(uid, message="Zara işi iptal oldu", as_of="2026-12-26T10:05:00+00:00"))
    assert r_amb["pending_clarification"] is not None
    assert len(r_amb["pending_clarification"]["options"]) == 2
    assert test_repo.cases.get(uid, r1["case_ids"][0])["status"] == "ACTIVE"
    assert test_repo.cases.get(uid, r2["case_ids"][0])["status"] == "ACTIVE"

    # UC-20 Kesin kapatma: PO-4099 iptal -> kapanmalı ve sonraki brifingde görünmemeli!
    run(chat.handle_message(uid, message="Zara PO-4099 işi iptal oldu", as_of="2026-12-26T10:10:00+00:00"))
    assert test_repo.cases.get(uid, r2["case_ids"][0])["status"] == "CLOSED"
    next_brf = brf_svc.generate_briefing(uid, period="NOON", as_of="2026-12-26T13:00:00+00:00", save=False)["content"]
    assert all(x["case_id"] != r2["case_ids"][0] for x in next_brf["expected_from_me"])


def test_uc23_uc24_uc25_counterparty_notes_hitl_draft_and_verified_lock(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    drafts = DraftService(test_repo.db)
    mem = MemoryService(test_repo.db)
    uid = yasemin_user["id"]

    # Geçmiş olumsuz tepki -> otomatik kaynaklı Muhatap Notu çıkarılmalı (UC-23)
    r_esc = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="n-1",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-3950 Escalation",
        body_text="This is the third time I am asking for a concrete date. Unacceptable delay!",
        sent_at="2026-10-14T09:00:00+00:00",
    )))
    notes = test_repo.notes.list_notes(uid, account_key="zara")
    assert len(notes) == 1
    assert notes[0]["source_message_id"] == r_esc["message_id"]

    # Taslak üretimi Muhatap Notunu dayanak göstermeli ve ASLA otomatik göndermemeli (UC-24)
    drf = run(drafts.generate_draft(uid, case_id=r_esc["case_ids"][0], draft_kind="CUSTOMER_REPLY"))
    assert drf["status"] == "PENDING"
    assert "Muhatap Notu" in drf["rationale_text"]
    assert drf["rationale_source_message_id"] == r_esc["message_id"]

    # UC-25: Kullanıcı notu sildiğinde (WRONG_NOTE), aynı kaynaktan tekrar yazılmamalı!
    mem.apply_feedback(uid, target_type="NOTE", target_id=notes[0]["id"], feedback_kind="WRONG_NOTE")
    assert test_repo.notes.list_notes(uid, account_key="zara") == []

    # LLM aynı notu tekrar üretmeye çalışsa bile ezilmemeli
    test_repo.notes.create_note({
        "user_id": uid,
        "account_key": "zara",
        "category": "SENSITIVITY",
        "insight_text": notes[0]["insight_text"],
        "source_message_id": r_esc["message_id"],
    })
    assert test_repo.notes.list_notes(uid, account_key="zara") == []

    # Mimari güvenlik kontrolü (ADR-0004): Kod tabanında Mail.Send veya sendMail olmamalı!
    app_root = Path(__file__).resolve().parents[1] / "src"
    for py_file in app_root.rglob("*.py"):
        src = py_file.read_text(encoding="utf-8")
        assert "/sendMail" not in src, f"Yasaklı otomatik gönderim ucu tespit edildi: {py_file}"
