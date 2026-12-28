"""Sıfır manuel kuralla soğuk başlangıç (Cold-Start Onboarding) servisi (UC-01).

Kullanıcının Gelen + Gönderilmiş (Sent Items) e-posta geçmişini tarayarak:
1. Düzenli iletişim kurduğu dış kurumları ve iç paydaşları çıkarır,
2. VIP adaylarını önerir,
3. Gönderilmiş Öğeler'den TR-Müşteri / EN-Müşteri / TR-İç Ekip yazım tonu örnekleri çıkarır,
4. Açık kalmış ve gözden kaçmış eski işleri ilk özet olarak döndürür.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from src.db.connection import DBConnection
from src.repositories.case_repository import CaseRepository
from src.repositories.message_repository import MessageRepository
from src.repositories.note_repository import NoteRepository
from src.repositories.user_repository import UserRepository
from src.services.sla_engine import SLAEngine


def _detect_lang(text: str) -> str:
    low = (text or "").lower()
    tr_hits = sum(1 for w in ("merhaba", "selam", "teşekkür", "tesekkur", "saygılar", "rica", "bugün", "yarın", "ekte", "ilgili") if w in low)
    en_hits = sum(1 for w in ("hello", "dear", "regards", "please", "thank you", "attached", "update", "confirm", "shipment") if w in low)
    return "en" if en_hits > tr_hits else "tr"


class OnboardingService:
    def __init__(self, db: DBConnection) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.messages = MessageRepository(db)
        self.cases = CaseRepository(db)
        self.notes = NoteRepository(db)

    def run_onboarding(self, user_id: str, *, as_of: str | None = None) -> dict[str, Any]:
        profile = self.users.get_profile(user_id)
        msgs = self.messages.list(user_id, as_of=as_of, limit=1000)

        ext_counts: Counter[str] = Counter()
        internal_counts: Counter[str] = Counter()
        tone_samples: dict[str, list[str]] = {"tr_customer": [], "en_customer": [], "tr_internal": []}

        for m in msgs:
            if m["is_newsletter"] or m["is_ooo"]:
                continue
            if m["counterparty_type"] != "INTERNAL" and m["account_key"] and m["account_key"] != "internal":
                ext_counts[m["account_key"]] += 1
            elif m["counterparty_type"] == "INTERNAL" and m["direction"] == "INBOUND":
                internal_counts[m["sender_email"]] += 1

            # Sent Items ton örnekleri çıkarımı (yalnızca kullanıcının kendi gönderdiği mailler!)
            if m["direction"] == "OUTBOUND" and len(m["body_clean"]) >= 30:
                lang = _detect_lang(m["body_clean"])
                bucket = "tr_internal" if m["counterparty_type"] == "INTERNAL" else f"{lang}_customer"
                if len(tone_samples[bucket]) < 3:
                    sample = m["body_clean"][:280]
                    if m["signature_text"]:
                        sample += "\n" + m["signature_text"].split("\n")[0]
                    tone_samples[bucket].append(sample)

        suggested_vips = [acc for acc, _ in ext_counts.most_common(5)]
        existing_vips = profile.get("vip_accounts", [])
        self.users.update_profile(
            user_id,
            {
                "tone_samples": tone_samples,
                # Kullanıcı VIP girmemişse önerilen ilk 3 hesabı otomatik başlangıç olarak ata
                "vip_accounts": existing_vips if existing_vips else suggested_vips[:3],
            },
        )

        sla_res = SLAEngine(self.db).evaluate_user(user_id, as_of=as_of)
        aging = SLAEngine(self.db).list_aging_forgotten(user_id, as_of=as_of)
        open_cases = self.cases.list(user_id, status="ACTIVE", as_of=as_of)
        notes = self.notes.list_notes(user_id, as_of=as_of)

        return {
            "scanned_messages": len(msgs),
            "discovered_external_accounts": [{"account_key": k, "message_count": v} for k, v in ext_counts.most_common(10)],
            "discovered_internal_contacts": [{"email": k, "message_count": v} for k, v in internal_counts.most_common(10)],
            "suggested_vips": suggested_vips,
            "tone_samples_extracted": {k: len(v) for k, v in tone_samples.items()},
            "active_cases_count": len(open_cases),
            "forgotten_aging_count": len(aging),
            "counterparty_notes_count": len(notes),
            "sla_summary": sla_res,
        }
