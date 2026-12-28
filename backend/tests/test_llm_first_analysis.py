"""LLM-öncelikli (Azure GPT-5.4) analiz hattı testleri.

Hiçbir regex anahtar kelimesi veya sabit firma adı içermeyen serbest bir e-postanın
doğrudan LLM yapısal çıktısıyla (MailAnalysisResult) vaka, aksiyon, kırmızı çizgi
uyarısı ve Muhatap Notu ürettiğini doğrular.
"""
from __future__ import annotations

import json

from src.ai.provider import LLMProvider
from src.schemas.ingest import EmailIngestRequest
from src.services.ingestion_service import IngestionService
from tests.conftest import run


class FakeGPT54Provider(LLMProvider):
    name = "azure-gpt-5.4"

    def __init__(self, responses: list[dict]) -> None:
        self._responses = list(responses)
        self.calls: list[dict] = []

    async def generate_json(self, *, system: str, user: str) -> dict | None:
        self.calls.append({"system": system, "user": user})
        return self._responses.pop(0) if self._responses else None

    async def generate_text(self, *, system: str, user: str) -> str | None:
        return "LLM özeti"


def test_llm_first_unseen_brand_multi_topic_and_action_matching(test_repo, yasemin_user, monkeypatch):
    uid = yasemin_user["id"]
    test_repo.users.update_profile(uid, {"vip_accounts": ["Nordic Glow"]})

    fake_llm = FakeGPT54Provider(
        responses=[
            # 1) İlk e-posta: regex'te hiç geçmeyen tamamen yeni bir firma ve serbest paragrafta 2 ayrı konu
            {
                "is_ooo": False,
                "is_newsletter": False,
                "topics": [
                    {
                        "matched_case_id": None,
                        "matched_action_id": None,
                        "link_reason": "Yeni İş Vakası",
                        "account_key": "nordic_glow",
                        "account_display": "Nordic Glow",
                        "counterparty_type": "EXTERNAL_CUSTOMER",
                        "case_title": "Nordic Glow — Kış Serisi Ambalaj Revizyonu",
                        "codes": ["NG-2027"],
                        "action_description": "Kış serisi cam şişe baskı numunesi tarihini netleştir",
                        "action_type": "CUSTOMER_REQUEST",
                        "ball_in_court": "ME",
                        "waiting_on": "anna@nordicglow.se",
                        "urgency": "HIGH",
                        "explicit_deadline": {
                            "year": 2027,
                            "month": 1,
                            "day": 1,
                            "hour": 14,
                            "minute": 0,
                            "source_phrase": "Cuma 14:00",
                        },
                        "requires_action": True,
                        "is_info_risk": False,
                        "is_interim_reply": False,
                        "closes_action": False,
                        "dissatisfaction": True,
                        "high_volume_or_quality": True,
                        "is_data_request": False,
                        "is_risk_delay": False,
                        "source_quote": "Yönetim kurulumuz geçen haftaki belirsizlikten dolayı oldukça tedirgin.",
                    },
                    {
                        "matched_case_id": None,
                        "matched_action_id": None,
                        "link_reason": "Yeni İş Vakası",
                        "account_key": "nordic_glow",
                        "account_display": "Nordic Glow",
                        "counterparty_type": "EXTERNAL_CUSTOMER",
                        "case_title": "Nordic Glow — Yıllık Maliyet Tablosu",
                        "codes": [],
                        "action_description": "Birim fiyat kırılımını bugün paylaş",
                        "action_type": "DATA_REQUEST",
                        "ball_in_court": "ME",
                        "waiting_on": "anna@nordicglow.se",
                        "urgency": "HIGH",
                        "explicit_deadline": None,
                        "requires_action": True,
                        "is_info_risk": False,
                        "is_interim_reply": False,
                        "closes_action": False,
                        "dissatisfaction": False,
                        "high_volume_or_quality": False,
                        "is_data_request": True,
                        "is_risk_delay": False,
                        "source_quote": "Birim fiyat kırılımını da gün bitmeden iletebilirseniz seviniriz.",
                    },
                ],
                "counterparty_note": {
                    "category": "SENSITIVITY",
                    "insight_text": "Nordic Glow yönetim kurulu takvim belirsizliğine karşı çok hassas; kesin tarih verilmeli.",
                    "source_quote": "Yönetim kurulumuz geçen haftaki belirsizlikten dolayı oldukça tedirgin.",
                },
            }
        ]
    )

    from src.services import mail_analyzer

    monkeypatch.setattr(mail_analyzer, "get_llm_provider", lambda: fake_llm)

    ing = IngestionService(test_repo.db)
    res = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="llm-unseen-1",
        sender="Anna Lind <anna@nordicglow.se>",
        to_recipients=["yasemin@rebul.com"],
        subject="Kış hazırlıkları hakkında",
        body_text=(
            "Merhaba Yasemin,\n\n"
            "Yönetim kurulumuz geçen haftaki belirsizlikten dolayı oldukça tedirgin; baskı numunesi ne zaman çıkar? "
            "Cuma 14:00'e kadar dönüş yapabilir misiniz? "
            "Birim fiyat kırılımını da gün bitmeden iletebilirseniz seviniriz."
        ),
        sent_at="2026-12-26T09:00:00+00:00",
    )))

    assert res["analyzed_by"] == "azure-gpt-5.4"
    assert len(fake_llm.calls) == 1
    llm_payload = json.loads(fake_llm.calls[0]["user"])
    assert llm_payload["user_timezone"] == "Europe/Istanbul"
    assert len(res["case_ids"]) == 2
    assert len(res["action_ids"]) == 2
    assert len(res["alert_ids"]) == 2
    first_action = test_repo.actions.get(uid, res["action_ids"][0])
    assert first_action["deadline_at"] == "2027-01-01T11:00:00+00:00"
    assert first_action["deadline_source"] == "EXPLICIT"

    # VIP eşlemesi LLM çıktısı üzerine deterministik profil kontrolüyle uygulanmalı
    c1 = test_repo.cases.get(uid, res["case_ids"][0])
    assert "VIP Müşteri" in c1["priority_reasons"]
    assert "Memnuniyetsizlik / Şikayet Sinyali" in c1["priority_reasons"]

    # LLM'in ürettiği kaynaklı Muhatap Notu kaydedilmeli
    notes = test_repo.notes.list_notes(uid, account_key="nordic_glow")
    assert len(notes) == 1
    assert "yönetim kurulu" in notes[0]["insight_text"].lower()
