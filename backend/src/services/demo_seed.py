"""Gerçekçi Rebul 6 aylık sentetik PoC veri seti, Çoklu Rol profilleri ve Replay Kontrol Noktaları.

- Profil A: Yasemin Sağır (yasemin@rebul.com / rebul2027) — Satış / Müşteri Temsilcisi
  Zara, Marks & Spencer, Sephora, iç fabrika/planlama/ÜR-GE/sourcing yazışmaları,
  taranmış PDF ek, SharePoint link uyarısı, ara yanıt ("aldık bakıyoruz"),
  giden taahhüt, geçmiş olumlu/olumsuz tepkiler, OOO ve bülten gürültüsü,
  unutulmuş eski mailler.
- Profil B: Selin Demir (selin.arge@rebul.com / rebul2027) — ÜR-GE Uzmanı (UC-03 genellik)
- Profil C: Murat Kaya (murat.sourcing@rebul.com / rebul2027) — Satın Alma Uzmanı (UC-03 genellik)
"""
from __future__ import annotations

from typing import Any

from src.core.security import hash_password
from src.db.connection import DBConnection
from src.repositories.message_repository import MessageRepository
from src.repositories.user_repository import UserRepository
from src.schemas.ingest import AttachmentIn, EmailIngestRequest
from src.services.briefing_service import BriefingService
from src.services.ingestion_service import IngestionService
from src.services.onboarding_service import OnboardingService
from src.services.sla_engine import SLAEngine

DEMO_PASSWORD = "rebul2027"

REPLAY_CHECKPOINTS: list[dict[str, str]] = [
    {
        "id": "cp_oct_escalation",
        "label": "14 Ekim 2026 — Zara Hassasiyet Günü (Sabah → Akşam)",
        "as_of": "2026-10-14T11:30:00+00:00",
        "description": "Zara'nın belirsiz tarihe tepki verdiği ve M&S maliyet talebinin geldiği kritik gün (Ekim sonrası mailler tamamen gizli).",
    },
    {
        "id": "cp_dec_silence",
        "label": "16 Aralık 2026 — İç Birim Sessizliği & Ara Yanıt",
        "as_of": "2026-12-16T15:00:00+00:00",
        "description": "Fabrika 2 gündür sessiz, Planlama 'aldık bakıyoruz' demiş; gelecekteki Aralık sonu cevaplarından sıfır sızıntı.",
    },
    {
        "id": "cp_current",
        "label": "26 Aralık 2026 — 6 Ay Sonu Güncel Tablo",
        "as_of": "2026-12-26T12:00:00+00:00",
        "description": "6 aylık verinin en güncel anlık görüntüsü: açık vakalar, unutulmuş eski mailler ve tüm Muhatap Notları.",
    },
]


def _yasemin_emails() -> list[EmailIngestRequest]:
    return [
        # 1) Geçmiş olumlu tepki (Eylül) — Zara proaktif net tarih verdiğimizde çok memnun kalmıştı (UC-23)
        EmailIngestRequest(
            internet_message_id="msg-zara-sep-01",
            conversation_id="conv-zara-3810",
            folder="SentItems",
            sender="Yasemin Sağır <yasemin@rebul.com>",
            to_recipients=["Maria Lopez <maria.lopez@zara.com>"],
            subject="Zara PO-3810 Autumn Body Mist — Confirmed Timeline",
            body_text=(
                "Dear Maria,\n\n"
                "We checked with production and confirmed exact shipment date for PO-3810 as September 28, 14:00. "
                "As backup, we also reserved 5,000 extra pumps.\n\n"
                "Best regards,\nYasemin Sağır"
            ),
            sent_at="2026-09-18T10:15:00+00:00",
        ),
        EmailIngestRequest(
            internet_message_id="msg-zara-sep-02",
            conversation_id="conv-zara-3810",
            folder="Inbox",
            sender="Maria Lopez <maria.lopez@zara.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="Re: Zara PO-3810 Autumn Body Mist — Confirmed Timeline",
            body_text=(
                "Dear Yasemin,\n\n"
                "Thank you for the clear timeline and proactive backup plan! Really appreciate how fast and transparent you handled PO-3810. "
                "Delivery approved and completed.\n\n"
                "Best regards,\nMaria"
            ),
            sent_at="2026-09-19T09:20:00+00:00",
        ),
        # 2) Geçmiş olumsuz tepki (14 Ekim) — Belirsiz "bakıyoruz" yanıtına Zara sert tepki verdi (UC-23)
        EmailIngestRequest(
            internet_message_id="msg-zara-oct-01",
            conversation_id="conv-zara-3950",
            folder="Inbox",
            sender="Maria Lopez <maria.lopez@zara.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="URGENT: Zara PO-3950 Cap Leakage Test — Still Waiting",
            body_text=(
                "Dear Yasemin,\n\n"
                "This is the third time I am asking for a concrete date on PO-3950 cap leakage test results. "
                "Saying 'we are looking into it' without a clear timeline is unacceptable and we may have to escalate to senior management.\n\n"
                "Maria Lopez"
            ),
            sent_at="2026-10-14T08:40:00+00:00",
        ),
        EmailIngestRequest(
            internet_message_id="msg-zara-oct-02",
            conversation_id="conv-zara-3950",
            folder="SentItems",
            sender="Yasemin Sağır <yasemin@rebul.com>",
            to_recipients=["Maria Lopez <maria.lopez@zara.com>"],
            subject="Re: URGENT: Zara PO-3950 Cap Leakage Test — Still Waiting",
            body_text=(
                "Dear Maria,\n\n"
                "Apologies for the delay. Confirmed lab test report will be in your inbox today at 16:00 sharp, "
                "and our R&D director approved the reinforced gasket option.\n\n"
                "Best regards,\nYasemin"
            ),
            sent_at="2026-10-14T10:00:00+00:00",
        ),
        # 3) Aralık: Çapraz zincirli ana iş — Zara PO-4012 (İngilizce müşteri + Türkçe iç fabrika/planlama, UC-06, UC-08, UC-15, UC-17)
        EmailIngestRequest(
            internet_message_id="msg-zara-dec-01",
            conversation_id="conv-zara-4012-ext",
            folder="Inbox",
            sender="Maria Lopez <maria.lopez@zara.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="Zara Spring Collection PO-4012 — 50,000 pcs Special Quality Spec",
            body_text=(
                "Dear Yasemin,\n\n"
                "Please find attached our signed purchase order and special quality specification for PO-4012 (50,000 pcs). "
                "Kindly confirm sample dispatch and revised shipment schedule.\n\n"
                "Best regards,\nMaria"
            ),
            sent_at="2026-12-14T08:30:00+00:00",
            attachments=[
                AttachmentIn(
                    filename="Zara_PO-4012_taranmis_siparis.pdf",
                    content_type="application/pdf",
                    text_override=(
                        "[OCR Sayfa 1]\nPURCHASE ORDER: PO-4012\nCustomer: ZARA / Inditex\n"
                        "Quantity: 50,000 pcs | Value: 185,000 EUR\nSpecial Quality Requirement: IFRA 51 + Leakage Test\n"
                        "Target Dispatch: 2026-12-29"
                    ),
                )
            ],
        ),
        # Farklı konu başlığıyla iç birimlere (Fabrika & Planlama) paslama — UC-06 & UC-15
        EmailIngestRequest(
            internet_message_id="msg-zara-dec-02",
            conversation_id="conv-zara-4012-int-fabrika",
            folder="SentItems",
            sender="Yasemin Sağır <yasemin@rebul.com>",
            to_recipients=["Ahmet Yılmaz (Fabrika) <ahmet.fabrika@rebul.com>"],
            subject="Zara yeni kapak testi ve dolum hattı teyidi — PO-4012 acil",
            body_text=(
                "Merhaba Ahmet Bey,\n\n"
                "Zara PO-4012 (50.000 adet) siparişi için özel sızdırmazlık testi ve dolum hattı termin teyidini "
                "en geç 2026-12-16 14:00'e kadar paylaşabilir misiniz? Müşteri net tarih bekliyor.\n\n"
                "Teşekkürler,\nYasemin"
            ),
            sent_at="2026-12-14T09:15:00+00:00",
        ),
        # Planlama ara yanıtı ("Aldık, bakıyoruz") — UC-17 (kapanmamalı, ACKNOWLEDGED_IN_PROGRESS!)
        EmailIngestRequest(
            internet_message_id="msg-zara-dec-03",
            conversation_id="conv-zara-4012-int-planlama",
            folder="SentItems",
            sender="Yasemin Sağır <yasemin@rebul.com>",
            to_recipients=["Ebru Kara (Planlama) <ebru.planlama@rebul.com>"],
            subject="PO-4012 Zara şişe stok ve yükleme planı",
            body_text=(
                "Selam Ebru,\n\n"
                "Zara PO-4012 için 50.000 adet şişe stok durumunu ve yükleme haftasını teyit edebilir misin?\n\n"
                "Sevgiler,\nYasemin"
            ),
            sent_at="2026-12-14T10:00:00+00:00",
        ),
        EmailIngestRequest(
            internet_message_id="msg-zara-dec-04",
            conversation_id="conv-zara-4012-int-planlama",
            folder="Inbox",
            sender="Ebru Kara (Planlama) <ebru.planlama@rebul.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="Re: PO-4012 Zara şişe stok ve yükleme planı",
            body_text=(
                "Merhaba Yasemin,\n\n"
                "Mailini aldım, depoyla inceliyoruz, kontrol edip haber vereceğim."
            ),
            sent_at="2026-12-14T11:45:00+00:00",
        ),
        # 4) Aynı gün veri talebi (Satış / Maliyet dosyası — UC-13) + SharePoint linki uyarısı (UC-08)
        EmailIngestRequest(
            internet_message_id="msg-ms-dec-01",
            conversation_id="conv-ms-5108",
            folder="Inbox",
            sender="Ömer Topçu <omer.topcu@rebul.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="Marks & Spencer PO-5108 yeni sezon maliyet dosyası ve sipariş adetleri",
            body_text=(
                "Merhaba Yasemin,\n\n"
                "Marks & Spencer PO-5108 için güncel maliyet dosyasını ve sipariş adetlerini bugün gün sonuna kadar paylaşabilir misin? "
                "Eski çalışma dosyasını şurada bıraktım: https://rebul.sharepoint.com/sites/sales/MS_PO5108_cost.xlsx\n\n"
                "Teşekkürler,\nÖmer"
            ),
            sent_at="2026-12-26T08:15:00+00:00",
        ),
        # 5) Gözden kaçmış eski müşteri e-postası (11 gün önce gelmiş, yanıtlanmamış — UC-14 FIFO)
        EmailIngestRequest(
            internet_message_id="msg-sephora-dec-01",
            conversation_id="conv-sephora-7720",
            folder="Inbox",
            sender="Claire Dubois <claire.dubois@sephora.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="Sephora Europe PO-7720 — 20,000 pcs Fragrance Gift Set Quote",
            body_text=(
                "Hello Yasemin,\n\n"
                "Could you please share the revised price and lead time for 20,000 pcs of the Atelier fragrance gift set (PO-7720)?\n\n"
                "Kind regards,\nClaire"
            ),
            sent_at="2026-12-15T11:00:00+00:00",
        ),
        # 6) Kullanıcının kendi verdiği taahhüt (Sent Items — UC-16)
        EmailIngestRequest(
            internet_message_id="msg-harrods-dec-01",
            conversation_id="conv-harrods-8811",
            folder="SentItems",
            sender="Yasemin Sağır <yasemin@rebul.com>",
            to_recipients=["Emma Clarke <emma.clarke@harrods.com>"],
            subject="Harrods PO-8811 Luxury Candle Sample",
            body_text=(
                "Dear Emma,\n\n"
                "I will share the updated IFRA certificate and sample tracking number by 2026-12-27 15:00.\n\n"
                "Best regards,\nYasemin"
            ),
            sent_at="2026-12-24T13:00:00+00:00",
        ),
        # 7) Rutin CC e-postası (aksiyon açmamalı — UC-09) + Bülten + OOO (UC-10)
        EmailIngestRequest(
            internet_message_id="msg-cc-routine-01",
            conversation_id="conv-office-routine",
            folder="Inbox",
            sender="İdari İşler <idari@rebul.com>",
            to_recipients=["tum-ekip@rebul.com"],
            cc_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="Haftalık yemek menüsü ve servis saatleri bilgilendirmesi",
            body_text="Merhaba, önümüzdeki hafta servis saatlerinde değişiklik yoktur. Bilginize.",
            sent_at="2026-12-25T09:00:00+00:00",
        ),
        EmailIngestRequest(
            internet_message_id="msg-newsletter-01",
            conversation_id="conv-news-01",
            folder="Inbox",
            sender="Cosmetics Digest <noreply@cosmeticsnews.com>",
            to_recipients=["yasemin@rebul.com"],
            subject="2027 Fragrance Trends Weekly Newsletter",
            body_text="Read our latest market trends. Click here to unsubscribe from this newsletter.",
            sent_at="2026-12-25T10:00:00+00:00",
        ),
        EmailIngestRequest(
            internet_message_id="msg-ooo-01",
            conversation_id="conv-zara-4012-int-fabrika",
            folder="Inbox",
            sender="Ahmet Yılmaz (Fabrika) <ahmet.fabrika@rebul.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="Automatic Reply: Out of Office",
            body_text="Merhaba, 26 Aralık tarihine kadar yıllık izindeyim. Acil durumlarda Mehmet Demir ile iletişime geçebilirsiniz.",
            sent_at="2026-12-15T09:00:00+00:00",
        ),
    ]


def _arge_emails() -> list[EmailIngestRequest]:
    """Profil B — ÜR-GE Uzmanı (satış dışında kod değiştirmeden çalışma kanıtı — UC-03)."""
    return [
        EmailIngestRequest(
            internet_message_id="arge-msg-01",
            conversation_id="conv-arge-frm-204",
            folder="Inbox",
            sender="Yasemin Sağır <yasemin@rebul.com>",
            to_recipients=["Selin Demir <selin.arge@rebul.com>"],
            subject="Formül FRM-204 maliyet dosyası ve stabilite verisi acil",
            body_text=(
                "Selam Selin,\n\n"
                "Zara için FRM-204 formülünün maliyet dosyasını ve alerjen raporunu bugün paylaşabilir misin?\n\n"
                "Teşekkürler"
            ),
            sent_at="2026-12-26T08:30:00+00:00",
        ),
        EmailIngestRequest(
            internet_message_id="arge-msg-02",
            conversation_id="conv-arge-esans-99",
            folder="SentItems",
            sender="Selin Demir <selin.arge@rebul.com>",
            to_recipients=["Esans Lab <lab@givaudan-supplier.com>"],
            subject="Esans tedarik LOT-998 numune ve IFRA sertifikası",
            body_text=(
                "Merhaba,\n\n"
                "LOT-998 esans numunesi için IFRA belgesini en geç 2026-12-24 16:00'ya kadar rica ediyoruz.\n\n"
                "İyi çalışmalar,\nSelin"
            ),
            sent_at="2026-12-22T09:00:00+00:00",
        ),
    ]


def _sourcing_emails() -> list[EmailIngestRequest]:
    """Profil C — Satın Alma Uzmanı (tedarikçi takibi — UC-03)."""
    return [
        EmailIngestRequest(
            internet_message_id="src-msg-01",
            conversation_id="conv-src-cap-310",
            folder="SentItems",
            sender="Murat Kaya <murat.sourcing@rebul.com>",
            to_recipients=["Cam Ambalaj Tedarik <sales@camambalaj.com>"],
            subject="PO-9310 100.000 adet cam şişe sevkiyat termin teyidi",
            body_text=(
                "Merhaba,\n\n"
                "PO-9310 100.000 adet cam şişe ambalaj tedarik yükleme tarihini 2026-12-24 gün sonuna kadar teyit eder misiniz?\n\n"
                "Teşekkürler,\nMurat"
            ),
            sent_at="2026-12-22T08:00:00+00:00",
        ),
    ]


def live_injection_preset(preset: str, as_of: str) -> EmailIngestRequest:
    """Demo anında tek tıkla enjekte edilecek canlı senaryo e-postaları (UC-28)."""
    if preset == "factory_delay":
        return EmailIngestRequest(
            internet_message_id=f"live-factory-delay-{as_of}",
            conversation_id="conv-zara-4012-int-fabrika",
            folder="Inbox",
            sender="Mehmet Demir (Fabrika) <mehmet.fabrika@rebul.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="ACİL: Hat 3 dolum arızası — Zara PO-4012 termin kayması",
            body_text=(
                "Merhaba Yasemin,\n\n"
                "Hat 3 kapak sıkma ünitesinde arıza nedeniyle Zara PO-4012 sevkiyatı 3 gün gecikecek ve "
                "29 Aralık yüklemesine yetişmeyecek. Alternatif olarak 20.000 adet kısmi sevkiyat yapabiliriz.\n\n"
                "Mehmet"
            ),
            sent_at=as_of,
        )
    if preset == "impatient_vip":
        return EmailIngestRequest(
            internet_message_id=f"live-impatient-vip-{as_of}",
            conversation_id="conv-zara-4012-ext",
            folder="Inbox",
            sender="Maria Lopez <maria.lopez@zara.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="Re: Zara Spring Collection PO-4012 — Still Waiting for Confirmation",
            body_text=(
                "Dear Yasemin,\n\n"
                "We are still waiting for your confirmed shipment date on PO-4012. "
                "This delay is disappointing and if we don't receive an exact timeline today, we will have to escalate.\n\n"
                "Maria"
            ),
            sent_at=as_of,
        )
    if preset == "same_day_cost":
        return EmailIngestRequest(
            internet_message_id=f"live-same-day-cost-{as_of}",
            conversation_id="conv-douglas-6020",
            folder="Inbox",
            sender="Serkan Ertan <serkan.ertan@rebul.com>",
            to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
            subject="Douglas PO-6020 acil maliyet dosyası ve sipariş adetleri",
            body_text=(
                "Merhaba Yasemin,\n\n"
                "Douglas PO-6020 (30.000 adet özel kalite kolonya) için güncel maliyet dosyası ve fiyat tablosunu "
                "bugün içinde paylaşabilir misin?\n\n"
                "Serkan"
            ),
            sent_at=as_of,
        )
    return EmailIngestRequest(
        internet_message_id=f"live-interim-{as_of}",
        conversation_id="conv-sephora-7720",
        folder="Inbox",
        sender="Planlama Ekibi <planlama@rebul.com>",
        to_recipients=["Yasemin Sağır <yasemin@rebul.com>"],
        subject="Re: Sephora PO-7720 termin kontrolü",
        body_text="Mailinizi aldım, bakıyoruz; depoyla teyit edip Cuma 14:00'te dönüş yapacağım.",
        sent_at=as_of,
    )


async def seed_demo_data(db: DBConnection) -> dict[str, Any]:
    """İlk açılışta 3 farklı rol profili ve 6 aylık sentetik veriyi idempotent olarak yükler."""
    user_repository = UserRepository(db)
    messages = MessageRepository(db)
    pw = hash_password(DEMO_PASSWORD)
    seed_users = [
        ("usr_yasemin", "yasemin@rebul.com", "Yasemin Sağır", "SALES", ["Zara", "Marks & Spencer", "Sephora", "Harrods"]),
        ("usr_arge", "selin.arge@rebul.com", "Selin Demir (ÜR-GE)", "R_AND_D", ["Zara"]),
        ("usr_sourcing", "murat.sourcing@rebul.com", "Murat Kaya (Satın Alma)", "SOURCING", ["Cam Ambalaj"]),
    ]
    for uid, email, name, role, vips in seed_users:
        user_repository.upsert_user(user_id=uid, email=email, full_name=name, role_profile=role, password_hash=pw)
        prof = user_repository.get_profile(uid)
        if not prof["vip_accounts"]:
            user_repository.update_profile(uid, {"vip_accounts": vips})

    ing = IngestionService(db)
    if not messages.list("usr_yasemin", limit=1):
        for mail in _yasemin_emails():
            await ing.ingest_email("usr_yasemin", mail)
        OnboardingService(db).run_onboarding("usr_yasemin", as_of="2026-12-26T12:00:00+00:00")
        BriefingService(db).generate_briefing("usr_yasemin", period="MORNING", as_of="2026-12-26T08:30:00+00:00")
        BriefingService(db).generate_briefing("usr_yasemin", period="NOON", as_of="2026-12-26T12:00:00+00:00")

    if not messages.list("usr_arge", limit=1):
        for mail in _arge_emails():
            await ing.ingest_email("usr_arge", mail)
        OnboardingService(db).run_onboarding("usr_arge", as_of="2026-12-26T12:00:00+00:00")
        SLAEngine(db).evaluate_user("usr_arge", as_of="2026-12-26T12:00:00+00:00")

    if not messages.list("usr_sourcing", limit=1):
        for mail in _sourcing_emails():
            await ing.ingest_email("usr_sourcing", mail)
        OnboardingService(db).run_onboarding("usr_sourcing", as_of="2026-12-26T12:00:00+00:00")
        SLAEngine(db).evaluate_user("usr_sourcing", as_of="2026-12-26T12:00:00+00:00")

    return {"seeded": True, "users": len(seed_users)}
