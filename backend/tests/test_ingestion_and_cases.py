"""UC-06, UC-07, UC-08, UC-09, UC-10 testleri."""
from __future__ import annotations

import base64
import io

import docx
import openpyxl

from src.schemas.ingest import AttachmentIn, EmailIngestRequest
from src.integrations.attachment_extractor import extract_attachment
from src.services.ingestion_service import IngestionService
from tests.conftest import run


def test_uc06_cross_thread_linking_and_separate_orders(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]

    # 1) İngilizce müşteri maili (PO-4012)
    r1 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-zara-1",
        conversation_id="thread-ext-1",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-4012 Sample Request",
        body_text="Please confirm dispatch date for PO-4012 (50,000 pcs).",
        sent_at="2026-12-14T08:00:00+00:00",
    )))
    # 2) Farklı konu başlığı + farklı thread ile Türkçe iç fabrika maili (aynı PO-4012)
    r2 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-zara-2",
        conversation_id="thread-int-99",
        folder="SentItems",
        sender="yasemin@rebul.com",
        to_recipients=["fabrika@rebul.com"],
        subject="Zara yeni kapak testi acil — PO-4012",
        body_text="Fabrika ekibi, Zara PO-4012 için termin teyidini rica ederim.",
        sent_at="2026-12-14T09:00:00+00:00",
    )))
    # 3) Aynı müşterinin BAMBAŞKA bir siparişi (PO-9999) — ayrı Vaka olmalı!
    r3 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-zara-3",
        conversation_id="thread-ext-2",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Zara PO-9999 New Summer Perfume",
        body_text="We need pricing for PO-9999 summer collection.",
        sent_at="2026-12-14T10:00:00+00:00",
    )))

    assert r1["case_ids"][0] == r2["case_ids"][0], "Farklı başlıklı iç yazışma aynı müşteri vakasına bağlanmalı"
    assert r3["case_ids"][0] != r1["case_ids"][0], "Aynı müşterinin farklı PO siparişi ayrı vaka olmalı"
    linked_msgs = test_repo.cases.list_messages(uid, r1["case_ids"][0])
    assert len(linked_msgs) == 2


def test_uc07_multi_topic_splitting(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]

    res = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-multi-1",
        sender="Serkan Ertan <serkan@rebul.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Bugünkü iki acil konu",
        body_text=(
            "1) Zara PO-4012 numunesi ne durumda, bugün teyit edebilir misin?\n"
            "2) Marks & Spencer PO-5108 yeni sezon maliyet tablosunu bugün paylaşabilir misin?"
        ),
        sent_at="2026-12-20T09:00:00+00:00",
    )))
    assert len(res["case_ids"]) == 2
    assert len(res["action_ids"]) == 2

    # Birini kapatınca diğeri açık kalmalı
    test_repo.actions.update(uid, res["action_ids"][0], {"state": "CLOSED", "closed_reason": "Tamamlandı"})
    open_actions = test_repo.actions.list(uid, states=["OPEN"])
    assert len(open_actions) == 1
    assert open_actions[0]["id"] == res["action_ids"][1]


def test_uc08_attachments_xlsx_docx_ocr_dedup_and_cloud_link(test_repo, yasemin_user, monkeypatch):
    # Gerçek XLSX oluştur
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Siparis Kodu", "Musteri", "Adet", "Hedef Tarih"])
    ws.append(["PO-6120", "Zara", "45000", "2026-12-30"])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    xlsx_b64 = base64.b64encode(xlsx_buf.getvalue()).decode("ascii")

    # Gerçek DOCX oluştur
    d = docx.Document()
    d.add_paragraph("Revize kalite şartnamesi: özel kalite IFRA 51 zorunludur.")
    docx_buf = io.BytesIO()
    d.save(docx_buf)
    docx_b64 = base64.b64encode(docx_buf.getvalue()).decode("ascii")

    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]

    # Gövdede sadece "ekte" var, PO-6120 ve 45000 adet XLSX içinde + SharePoint linki var
    r1 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-att-1",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Güncel sipariş ektedir",
        body_text="Detaylar ektedir. Ayrıca dosya linki: https://rebul.sharepoint.com/sites/docs/spec.xlsx",
        sent_at="2026-12-20T10:00:00+00:00",
        attachments=[
            AttachmentIn(filename="siparis.xlsx", content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", content_base64=xlsx_b64),
            AttachmentIn(filename="kalite.docx", content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", content_base64=docx_b64),
            AttachmentIn(filename="bozuk.pdf", content_type="application/pdf", content_base64=base64.b64encode(b"%PDF-broken-encrypted").decode("ascii")),
        ],
    )))
    case = test_repo.cases.get(uid, r1["case_ids"][0])
    assert "PO-6120" in case["extracted_codes"], "XLSX içindeki PO kodu vakaya yansımalı"
    assert case["has_manual_check_warning"] is True
    assert "sharepoint" in (case["manual_check_note"] or "").lower()

    # Aynı XLSX ikinci mailde tekrar geldiğinde sha256 dedup çalışmalı
    r2 = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-att-2",
        conversation_id="same-chain",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Re: Güncel sipariş ektedir",
        body_text="Tekrar iletiyorum.",
        sent_at="2026-12-20T11:00:00+00:00",
        attachments=[
            AttachmentIn(filename="siparis.xlsx", content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", content_base64=xlsx_b64),
        ],
    )))
    atts2 = test_repo.messages.list_attachments(uid, r2["message_id"])
    assert atts2[0]["status"] == "DEDUP_REUSED"

    # PaddleOCR fallback yolu mock ile doğrulanır (taranmış PDF)
    from src.integrations import attachment_extractor as ae
    from src.integrations.ocr import OcrResult

    monkeypatch.setattr(ae, "is_ocr_available", lambda: True)
    monkeypatch.setattr(ae, "ocr_pdf_bytes", lambda _b: OcrResult(text="PO-8899 Taranmis Siparis 60000 adet", page_count=1, avg_confidence=0.95))
    ext = extract_attachment("taranmis.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")
    assert ext.ocr_used is True
    assert "PO-8899" in (ext.extracted_text or "")


def test_uc09_cc_rule_action_vs_info_risk(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]

    # 1) Rutin CC -> ne aksiyon ne alarm açmalı
    r_routine = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-cc-1",
        sender="İdari İşler <idari@rebul.com>",
        to_recipients=["ekip@rebul.com"],
        cc_recipients=["yasemin@rebul.com"],
        subject="Haftalık servis bilgilendirmesi",
        body_text="Önümüzdeki hafta servis saatleri aynı kalacaktır.",
        sent_at="2026-12-20T09:00:00+00:00",
    )))
    assert r_routine["action_ids"] == []
    assert r_routine["alert_ids"] == []

    # 2) Gecikme riski içeren CC -> görev açmadan INFO_RISK notu üretmeli
    r_risk = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-cc-2",
        sender="Fabrika <fabrika@rebul.com>",
        to_recipients=["planlama@rebul.com"],
        cc_recipients=["yasemin@rebul.com"],
        subject="Zara PO-4012 hat arızası",
        body_text="Hat 2 arıza nedeniyle sevkiyat 2 gün gecikecek.",
        sent_at="2026-12-20T10:00:00+00:00",
    )))
    assert r_risk["action_ids"] == []
    assert len(r_risk["alert_ids"]) == 1
    alerts = test_repo.alerts.list(uid)
    assert alerts[0]["alert_kind"] == "INFO_RISK"

    # 3) CC'de ama doğrudan @Yasemin'e soru -> aksiyon açmalı
    r_direct = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-cc-3",
        sender="Besim <besim@rebul.com>",
        to_recipients=["omer@rebul.com"],
        cc_recipients=["yasemin@rebul.com"],
        subject="Zara fiyat onayı",
        body_text="@Yasemin bunu bugün onaylayabilir misin?",
        sent_at="2026-12-20T11:00:00+00:00",
    )))
    assert len(r_direct["action_ids"]) == 1


def test_uc10_quoted_strip_ooo_and_newsletter(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]

    # 1) Eski alıntıda "ACİL ŞİKAYET" var ama yeni mesaj sadece "Teşekkürler, teslim alındı" -> yeni alarm YOK!
    r_quoted = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-q-1",
        sender="Maria <maria@zara.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Re: Zara PO-3001",
        body_text=(
            "Teşekkürler, teslim alındı.\n\n"
            "-----Original Message-----\n"
            "From: Maria\nSubject: ACİL ŞİKAYET\n"
            "Bu durum kabul edilemez, siparişi iptal edeceğiz!"
        ),
        sent_at="2026-12-20T12:00:00+00:00",
    )))
    assert r_quoted["alert_ids"] == []

    # 2) İç takip başlat + OOO yanıtı gelsin -> OOO bekleyen aksiyonu ASLA kapatmamalı!
    r_sent = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-int-1",
        conversation_id="conv-ooo-test",
        folder="SentItems",
        sender="yasemin@rebul.com",
        to_recipients=["ahmet@rebul.com"],
        subject="PO-4455 termin teyidi",
        body_text="Ahmet Bey, PO-4455 termin tarihini paylaşabilir misiniz?",
        sent_at="2026-12-20T13:00:00+00:00",
    )))
    r_ooo = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-ooo-1",
        conversation_id="conv-ooo-test",
        sender="ahmet@rebul.com",
        to_recipients=["yasemin@rebul.com"],
        subject="Automatic Reply: Out of Office",
        body_text="Yıllık izindeyim. Acil durumlarda Mehmet Demir ile görüşebilirsiniz.",
        sent_at="2026-12-20T13:05:00+00:00",
    )))
    assert r_ooo["status"] == "ooo_recorded"
    act = test_repo.actions.get(uid, r_sent["action_ids"][0])
    assert act["state"] == "OPEN"

    # 3) Bülten elenmeli
    r_news = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="m-news-1",
        sender="Newsletter <noreply@promo.com>",
        to_recipients=["yasemin@rebul.com"],
        subject="Weekly Digest",
        body_text="Special offers. Click unsubscribe here.",
        sent_at="2026-12-20T14:00:00+00:00",
    )))
    assert r_news["status"] == "filtered_newsletter"
