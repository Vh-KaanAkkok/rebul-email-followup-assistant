"""UC-11, UC-12, UC-13, UC-14, UC-15, UC-16, UC-17, UC-18 testleri."""
from __future__ import annotations

from src.schemas.ingest import EmailIngestRequest
from src.services.ingestion_service import IngestionService
from src.services.sla_engine import SLAEngine, add_working_hours, parse_iso
from tests.conftest import run


def test_sla_uses_istanbul_calendar_for_as_of_and_working_hours(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]
    result = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="local-workday",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-7100 follow-up",
        body_text="Please confirm the delivery status for PO-7100.",
        sent_at="2026-12-25T06:00:00+00:00",
    )))
    action_id = result["action_ids"][0]
    test_repo.actions.update(uid, action_id, {"deadline_at": "2026-12-29T06:00:00+00:00"})

    sla_result = SLAEngine(test_repo.db).evaluate_user(
        uid, as_of="2026-12-28T00:30:00+03:00"
    )

    assert sla_result["as_of"] == "2026-12-27T21:30:00+00:00"
    assert test_repo.actions.get(uid, action_id)["checkpoint_stage"] == 1
    assert add_working_hours(parse_iso("2026-12-21T06:00:00+00:00"), 1).isoformat() == "2026-12-21T07:00:00+00:00"


def test_uc11_uc12_uc13_priority_dissatisfaction_and_same_day_data(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]

    # UC-11: VIP + yüksek hacim
    r_vip = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="p-vip",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-7001 50,000 pcs",
        body_text="We need 50,000 pcs with special quality IFRA documentation.",
        sent_at="2026-12-21T09:00:00+00:00",
    )))
    # UC-12: Kibar ama gergin memnuniyetsizlik (EN)
    r_dis = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="p-dis",
        sender="John <john@marksandspencer.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="PO-7002 follow up",
        body_text="This is the third time I am asking and we are still waiting for a reply.",
        sent_at="2026-12-21T09:30:00+00:00",
    )))
    # UC-13: Aynı gün veri talebi (maliyet dosyası)
    r_data = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="p-data",
        sender="Ömer <omer@rebul.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Maliyet dosyası talebi",
        body_text="Yeni sezon maliyet dosyasını ve sipariş adetlerini bugün paylaşabilir misin?",
        sent_at="2026-12-21T10:00:00+00:00",
    )))
    # Sıradan düşük öncelikli bilgilendirme maili -> kritik alarm ÜRETMEMELİ (yanlış alarm dengesi)
    r_norm = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="p-norm",
        sender="Ali <ali@rebul.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Toplantı odası notu",
        body_text="Yarınki sunum için projektörü kontrol edebiliriz.",
        sent_at="2026-12-21T10:15:00+00:00",
    )))

    assert len(r_vip["alert_ids"]) == 1
    assert len(r_dis["alert_ids"]) == 1
    assert len(r_data["alert_ids"]) == 1
    assert r_norm["alert_ids"] == []

    alerts = {a["id"]: a for a in test_repo.alerts.list(uid)}
    assert alerts[r_dis["alert_ids"][0]]["alert_kind"] == "DISSATISFACTION_RISK"
    assert "third time" in alerts[r_dis["alert_ids"][0]]["source_quote"].lower()
    assert alerts[r_data["alert_ids"][0]]["alert_kind"] == "SAME_DAY_DATA_REQUEST"


def test_uc14_uc15_uc16_uc17_silence_commitments_interim_and_fifo(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    sla = SLAEngine(test_repo.db)
    uid = yasemin_user["id"]

    # UC-15: İç birime gönderilen ve hiç cevap gelmeyen mail (Pazartesi 09:00)
    r_int = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="s-int-1",
        conversation_id="conv-silence-1",
        folder="SentItems",
        sender="yasemin@rebul.com",
        to_recipients=["fabrika@rebul.com"],
        subject="Zara PO-4100 dolum hattı teyidi",
        body_text="Fabrika ekibi, Zara PO-4100 dolum tarihini en geç 2026-12-16 14:00'e kadar iletebilir misiniz?",
        sent_at="2026-12-14T09:00:00+00:00",
    )))

    # UC-17: "Aldık, bakıyoruz" ara yanıtı -> işi KAPATMAMALI, ACKNOWLEDGED_IN_PROGRESS yapmalı!
    r_int2 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="s-int-2",
        conversation_id="conv-interim-1",
        folder="SentItems",
        sender="yasemin@rebul.com",
        to_recipients=["planlama@rebul.com"],
        subject="Sephora PO-4200 şişe stok kontrolü",
        body_text="Sephora PO-4200 şişe stoklarını teyit edebilir misiniz?",
        sent_at="2026-12-14T09:30:00+00:00",
    )))
    run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="s-int-2-ack",
        conversation_id="conv-interim-1",
        sender="planlama@rebul.com",
        to_recipients=["yasemin@rebul.com"],
        subject="Re: Sephora PO-4200 şişe stok kontrolü",
        body_text="Mailini aldım, bakıyoruz; Cuma 14:00'te dönüş yapacağım.",
        sent_at="2026-12-14T11:00:00+00:00",
    )))
    act_interim = test_repo.actions.get(uid, r_int2["action_ids"][0])
    assert act_interim["state"] == "ACKNOWLEDGED_IN_PROGRESS"
    assert act_interim["deadline_source"] == "EXPLICIT"

    # UC-16: Kullanıcının kendi verdiği giden taahhüt
    r_comm = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="s-comm-1",
        folder="SentItems",
        sender="yasemin@rebul.com",
        to_recipients=["emma@harrods.com"],
        subject="Harrods PO-8811",
        body_text="I will share the revised price table by 2026-12-16 15:00.",
        sent_at="2026-12-14T10:00:00+00:00",
    )))
    act_comm = test_repo.actions.get(uid, r_comm["action_ids"][0])
    assert act_comm["ball_in_court"] == "ME"
    assert act_comm["action_type"] == "COMMITMENT"

    # Yeni mail gelmeden zaman 16 Aralık 16:00'ya ilerlediğinde deterministik SLA alarmları tetiklenmeli!
    res_sla = sla.evaluate_user(uid, as_of="2026-12-16T16:00:00+00:00")
    assert res_sla["alerts_triggered"] >= 2
    act_silent = test_repo.actions.get(uid, r_int["action_ids"][0])
    assert act_silent["checkpoint_stage"] == 3
    assert act_silent["state"] == "ASK_USER"

    # UC-14: 26 Aralık'ta 12 günlük cevapsız işler FIFO listesinde görünmeli
    aging = sla.list_aging_forgotten(uid, as_of="2026-12-26T12:00:00+00:00")
    assert len(aging) >= 2
    assert aging[0]["age_days"] >= 10


def test_uc18_sub_action_closure_and_dormant_wake(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    sla = SLAEngine(test_repo.db)
    uid = yasemin_user["id"]

    r1 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="d-1",
        conversation_id="conv-d-1",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-5500 Maliyet ve Numune",
        body_text="Please share PO-5500 cost approval.",
        sent_at="2026-11-01T09:00:00+00:00",
    )))
    r2 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="d-2",
        conversation_id="conv-d-int",
        folder="SentItems",
        sender="yasemin@rebul.com",
        to_recipients=["fabrika@rebul.com"],
        subject="PO-5500 numune üretimi",
        body_text="Zara PO-5500 numune üretim durumunu paylaşır mısınız?",
        sent_at="2026-11-01T10:00:00+00:00",
    )))
    case_id = r1["case_ids"][0]
    assert r2["case_ids"][0] == case_id

    # 1. alt aksiyonu kapat -> 2. alt aksiyon açık olduğu için Vaka ACTIVE kalmalı
    test_repo.actions.update(uid, r1["action_ids"][0], {"state": "CLOSED", "closed_at": "2026-11-02T10:00:00+00:00"})
    sla.evaluate_user(uid, as_of="2026-11-28T10:00:00+00:00")
    assert test_repo.cases.get(uid, case_id)["status"] == "ACTIVE"

    # 2. alt aksiyonu da kapat + 25 gün hareketsizlik -> DORMANT'a geçmeli
    test_repo.actions.update(uid, r2["action_ids"][0], {"state": "CLOSED", "closed_at": "2026-11-02T11:00:00+00:00"})
    sla.evaluate_user(uid, as_of="2026-11-28T10:00:00+00:00")
    assert test_repo.cases.get(uid, case_id)["status"] == "DORMANT"

    # Haftalar sonra yeni mail gelince DORMANT vaka geçmişiyle birlikte ACTIVE'e uyanmalı!
    r3 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="d-3",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="PO-5500 post-delivery feedback",
        body_text="We noticed a minor cap issue on PO-5500 batch.",
        sent_at="2026-12-05T10:00:00+00:00",
    )))
    assert r3["case_ids"][0] == case_id
    assert test_repo.cases.get(uid, case_id)["status"] == "ACTIVE"
