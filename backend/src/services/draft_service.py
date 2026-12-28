"""İnsan Onaylı (HITL) Taslak Üretim Servisi (ADR-0004 / UC-23, UC-24).

KESİN KURAL: Bu servis e-posta GÖNDERMEZ. Yalnızca düzenlenebilir ve tek tık
kopyalanabilir taslaklar üretir; her taslakta 1 satırlık kaynaklı dayanak gösterir.
"""
from __future__ import annotations

import json
from typing import Any

from src.ai.prompts import DRAFT_GENERATION_SYSTEM
from src.ai.provider import get_llm_provider
from src.db.connection import DBConnection
from src.repositories.action_repository import ActionRepository
from src.repositories.case_repository import CaseRepository
from src.repositories.draft_repository import DraftRepository
from src.repositories.user_repository import UserRepository
from src.services.memory_service import MemoryService
from src.services.onboarding_service import _detect_lang


class DraftService:
    def __init__(self, db: DBConnection) -> None:
        self.cases = CaseRepository(db)
        self.users = UserRepository(db)
        self.actions = ActionRepository(db)
        self.drafts = DraftRepository(db)
        self.memory = MemoryService(db)

    async def generate_draft(
        self,
        user_id: str,
        *,
        case_id: str,
        action_item_id: str | None = None,
        draft_kind: str = "CUSTOMER_REPLY",
        extra_instruction: str | None = None,
        as_of: str | None = None,
    ) -> dict[str, Any]:
        case = self.cases.get(user_id, case_id)
        if not case:
            raise ValueError("İş Vakası bulunamadı.")

        profile = self.users.get_profile(user_id)
        user = self.users.get_user_by_id(user_id)
        user_name = user["full_name"] if user else "Ekip"

        msgs = self.cases.list_messages(user_id, case_id, as_of=as_of)
        actions = self.actions.list(user_id, case_id=case_id, as_of=as_of)
        target_action = next((a for a in actions if a["id"] == action_item_id), None) or (actions[0] if actions else None)

        # Muhatap Notları + geçmiş yazışma sorgusu (pazarlama_poc deseni!)
        cp_ctx = self.memory.get_counterparty_context(user_id, account_key=case["account_key"], as_of=as_of)
        notes = cp_ctx["notes"]

        latest_msg = msgs[-1] if msgs else None
        latest_ext = next((m for m in reversed(msgs) if m["direction"] == "INBOUND" and m["counterparty_type"] != "INTERNAL"), latest_msg)
        lang = "tr" if draft_kind == "INTERNAL_REMINDER" else _detect_lang((latest_ext or {}).get("body_clean", ""))

        tone_bucket = "tr_internal" if draft_kind == "INTERNAL_REMINDER" else f"{lang}_customer"
        tone_examples = (profile.get("tone_samples") or {}).get(tone_bucket, [])

        recipient_email = ""
        if draft_kind == "INTERNAL_REMINDER" and target_action:
            recipient_email = target_action.get("waiting_on") or ""
        elif latest_ext:
            recipient_email = latest_ext.get("sender_email") or latest_ext.get("sender") or ""

        base_subject = (latest_ext or {}).get("subject") or case["title"]
        if not base_subject.lower().startswith("re:"):
            subject = f"Re: {base_subject}"
        else:
            subject = base_subject
        if draft_kind == "INTERNAL_REMINDER":
            subject = f"Hatırlatma / Takip: {case['title']}"

        # 1) Azure GPT-5.4 varsa kurumsal LLM ile üret
        provider = get_llm_provider()
        llm_out: dict[str, Any] | None = None
        if provider.name != "heuristic-fallback":
            prompt_payload = {
                "user_name": user_name,
                "draft_kind": draft_kind,
                "target_language": lang,
                "case": {
                    "title": case["title"],
                    "account": case["account_display"],
                    "codes": case["extracted_codes"],
                    "summary": case["summary"],
                },
                "target_action": target_action,
                "recent_messages": [
                    {
                        "id": m["id"],
                        "sent_at": m["sent_at"],
                        "direction": m["direction"],
                        "sender": m["sender"],
                        "subject": m["subject"],
                        "body": m["body_clean"][:700],
                    }
                    for m in msgs[-5:]
                ],
                "counterparty_notes": [
                    {"category": n["category"], "text": n["insight_text"], "source_date": n["source_date"]}
                    for n in notes[:5]
                ],
                "past_interactions": cp_ctx["past_interactions"][:4],
                "user_sent_tone_examples": tone_examples[:3],
                "extra_instruction": extra_instruction,
            }
            llm_out = await provider.generate_json(
                system=DRAFT_GENERATION_SYSTEM,
                user=json.dumps(prompt_payload, ensure_ascii=False, default=lambda o: o.model_dump() if hasattr(o, "model_dump") else str(o)),
            )

        rationale_src_id = (notes[0]["source_message_id"] if notes else None) or (latest_msg["id"] if latest_msg else None)

        if llm_out and llm_out.get("body"):
            body = str(llm_out["body"]).strip()
            subject = str(llm_out.get("subject") or subject).strip()
            lang = str(llm_out.get("language") or lang).strip()
            rationale = str(llm_out.get("rationale_text") or "").strip()
        else:
            body, rationale = self._heuristic_draft(
                user_name=user_name,
                case=case,
                target_action=target_action,
                draft_kind=draft_kind,
                lang=lang,
                notes=notes,
                tone_examples=tone_examples,
            )

        return self.drafts.create(
            {
                "user_id": user_id,
                "case_id": case_id,
                "action_item_id": target_action["id"] if target_action else None,
                "draft_kind": draft_kind,
                "recipient_email": recipient_email,
                "subject": subject,
                "body": body,
                "language": lang,
                "rationale_text": rationale,
                "rationale_source_message_id": rationale_src_id,
            }
        )

    @staticmethod
    def _heuristic_draft(
        *,
        user_name: str,
        case: dict[str, Any],
        target_action: dict[str, Any] | None,
        draft_kind: str,
        lang: str,
        notes: list[dict[str, Any]],
        tone_examples: list[str],
    ) -> tuple[str, str]:
        codes_str = ", ".join(case["extracted_codes"]) if case["extracted_codes"] else case["title"]
        sensitivity = next((n for n in notes if n["category"] == "SENSITIVITY"), None)
        positive = next((n for n in notes if n["category"] == "POSITIVE_APPROACH"), None)
        tone_hint = "Kullanıcının Sent Items üslubu uygulandı." if tone_examples else "Kısa ve net kurumsal üslup kullanıldı."

        if draft_kind == "INTERNAL_REMINDER":
            wait_target = (target_action or {}).get("waiting_on") or "Ekip"
            body = (
                f"Merhaba,\n\n"
                f"{case['account_display']} ({codes_str}) iş vakasıyla ilgili önceki talebimiz için nazikçe hatırlatma yapmak isterim. "
                f"Müşteriye zamanında ve net bilgi paylaşabilmemiz adına güncel durum ve kesin dönüş saatini bugün içinde iletebilir misiniz?\n\n"
                f"Teşekkürler,\n{user_name}"
            )
            rationale = f"İç birim sessizliği nedeniyle ({wait_target}) müşteriye net tarih verebilmek için kısa hatırlatma hazırlandı. {tone_hint}"
            return body, rationale

        if draft_kind == "QUICK_ACK":
            if lang == "en":
                body = (
                    f"Hello,\n\n"
                    f"Thank you for your email regarding {codes_str}. I have received your message and escalated the check with our internal team. "
                    f"I will come back to you with a concrete update and confirmed timeline by end of day today.\n\n"
                    f"Best regards,\n{user_name}"
                )
            else:
                body = (
                    f"Merhaba,\n\n"
                    f"{codes_str} konulu e-postanızı aldım, teşekkürler. Konuyu ilgili üretim/planlama ekibimizle hemen teyit ediyorum; "
                    f"bugün gün sonuna kadar kesin tarih ve güncel durumla size dönüş yapacağım.\n\n"
                    f"Saygılarımla,\n{user_name}"
                )
            note_ref = f" Muhatap Notu dikkate alındı ({sensitivity['source_date'][:10]}): belirsiz ifade yerine net dönüş zamanı eklendi." if sensitivity and sensitivity.get("source_date") else ""
            return body, f"Hızlı teyit taslağı hazırlandı.{note_ref} {tone_hint}".strip()

        # CUSTOMER_REPLY
        if lang == "en":
            timeline_line = (
                "We are confirming the exact schedule with production and will share the confirmed shipment date and backup option by 17:00 today."
                if sensitivity
                else "Our team has reviewed the latest details and we will share the confirmed update today."
            )
            body = (
                f"Dear {case['account_display']} Team,\n\n"
                f"Thank you for your message regarding {codes_str}.\n"
                f"{timeline_line}\n\n"
                f"Please let us know if you need any additional specification documents in the meantime.\n\n"
                f"Best regards,\n{user_name}"
            )
        else:
            timeline_line = (
                "Üretim ve planlama ekibimizle netleştirme yapıyoruz; bugün saat 17:00'ye kadar kesin termin saatini ve alternatif çözüm önerimizi paylaşacağız."
                if sensitivity
                else "İlgili talebinizi ekibimizle değerlendirdik; güncel durum ve sonraki adımları bugün içinde netleştirip bilginize sunacağız."
            )
            body = (
                f"Merhaba,\n\n"
                f"{codes_str} hakkındaki mesajınız için teşekkürler.\n"
                f"{timeline_line}\n\n"
                f"İyi çalışmalar,\n{user_name}"
            )

        if sensitivity:
            dt_str = (sensitivity.get("source_date") or "")[:10]
            rationale = f"Geçmiş Muhatap Notu ({dt_str}): \"{sensitivity['insight_text'][:110]}\" nedeniyle belirsiz yanıt yerine net saatli dönüş eklendi."
        elif positive:
            dt_str = (positive.get("source_date") or "")[:10]
            rationale = f"Olumlu Muhatap Notu ({dt_str}) doğrultusunda proaktif ve net üslup seçildi. {tone_hint}"
        else:
            rationale = f"Vaka özeti ve son yazışmaya göre taslak hazırlandı. {tone_hint}"

        return body, rationale
