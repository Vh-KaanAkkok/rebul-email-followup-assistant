"""Uçtan uca e-posta alım ve İş Vakası (Case) orkestratörü.

Sorumluluk ayrımı:
- Deterministik ön işleme: hariç tutma filtreleri, dedup, alıntı/imza temizliği, ek/OCR çıkarımı
- Semantik anlama: `MailAnalyzer` (Azure GPT-5.4 birincil; çevrimdışı testte yedek)
- Kalıcı durum güncelleme: Case birleştirme, Aksiyon yaşam döngüsü, kırmızı çizgi Uyarıları, Muhatap Notları
"""
from __future__ import annotations

import base64
import hashlib
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from src.core.config import settings
from src.db.connection import DBConnection
from src.core.mailaddr import account_key_from_domain, domain_matches, email_domain, extract_email
from src.core.textfold import tr_fold
from src.repositories.action_repository import ActionRepository
from src.repositories.alert_repository import AlertRepository
from src.repositories.case_repository import CaseRepository
from src.repositories.message_repository import MessageRepository
from src.repositories.note_repository import NoteRepository
from src.repositories.user_repository import UserRepository
from src.domain.analysis_models import TopicAnalysis
from src.schemas.ingest import EmailIngestRequest
from src.integrations.attachment_extractor import compute_sha256, extract_attachment
from src.integrations.zones import clean_email_body
from src.services.mail_analyzer import MailAnalyzer
from src.services.sla_engine import add_working_hours, compute_next_checkpoint, parse_iso


class IngestionService:
    def __init__(self, db: DBConnection) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.messages = MessageRepository(db)
        self.cases = CaseRepository(db)
        self.actions = ActionRepository(db)
        self.notes = NoteRepository(db)
        self.alerts = AlertRepository(db)
        self.analyzer = MailAnalyzer(db)

    async def ingest_email(self, user_id: str, req: EmailIngestRequest) -> dict[str, Any]:
        profile = self.users.get_profile(user_id)
        user = self.users.get_user_by_id(user_id)
        user_email = profile["user_email"].lower()

        # 1) Hariç tutma kontrolü (UC-04: Kişisel / İK / Gizli klasör veya gönderen)
        sender_email = extract_email(req.sender)
        if tr_fold(req.folder) in {tr_fold(f) for f in profile.get("exclude_folders", [])}:
            return {"status": "excluded", "reason": "exclude_folder", "internet_message_id": req.internet_message_id}
        if sender_email and sender_email in {s.lower() for s in profile.get("exclude_senders", [])}:
            return {"status": "excluded", "reason": "exclude_sender", "internet_message_id": req.internet_message_id}

        # 2) Idempotency dedup
        internet_id = req.internet_message_id or (
            "gen:" + hashlib.sha1(f"{req.sender}|{req.subject}|{req.sent_at}|{req.body_text[:120]}".encode()).hexdigest()[:24]
        )
        existing = self.messages.get_by_internet_id(user_id, internet_id)
        if existing:
            return {"status": "duplicate", "message_id": existing["id"]}

        # 3) Yön, alıcı rolü ve gövde temizliği (alıntı, imza, harici link)
        is_sent_folder = tr_fold(req.folder) in {"sent", "sentitems", "sent items", "gonderilmis ogeler", "gonderilmis"}
        direction = "OUTBOUND" if (sender_email == user_email or (is_sent_folder and not sender_email)) else "INBOUND"
        to_emails = [extract_email(x) for x in req.to_recipients]
        cc_emails = [extract_email(x) for x in req.cc_recipients]
        recipient_role = (
            "SENDER" if direction == "OUTBOUND"
            else ("TO" if (user_email in to_emails or not cc_emails) else ("CC" if user_email in cc_emails else "TO"))
        )

        cleaned = clean_email_body(req.subject, req.body_text, sender=req.sender)
        internal_domains = settings.internal_domain_set
        other_emails = to_emails + cc_emails if direction == "OUTBOUND" else [sender_email]
        ext_domains = [email_domain(e) for e in other_emails if email_domain(e) and not domain_matches(email_domain(e), internal_domains)]
        acc_key = (account_key_from_domain(ext_domains[0]) or ext_domains[0]) if ext_domains else "internal"
        cp_type = "EXTERNAL_CUSTOMER" if ext_domains else "INTERNAL"

        warnings: list[str] = []
        if cleaned.external_links:
            warnings.append(f"Harici bulut bağlantısı tespit edildi ({', '.join(cleaned.external_links[:2])}) — manuel kontrol önerilir.")

        msg = self.messages.insert(
            {
                "user_id": user_id,
                "internet_message_id": internet_id,
                "conversation_id": req.conversation_id,
                "in_reply_to": req.in_reply_to,
                "folder": req.folder,
                "direction": direction,
                "recipient_role": recipient_role,
                "sender": req.sender,
                "sender_email": sender_email,
                "to_recipients": req.to_recipients,
                "cc_recipients": req.cc_recipients,
                "subject": req.subject,
                "body_clean": cleaned.body_clean,
                "body_raw": req.body_text,
                "body_html": req.body_html,
                "signature_text": cleaned.signature_text,
                "sent_at": req.sent_at,
                "web_link": req.web_link,
                "counterparty_type": cp_type,
                "account_key": acc_key,
                "is_ooo": cleaned.is_ooo,
                "is_newsletter": cleaned.is_newsletter,
                "external_links": cleaned.external_links,
                "manual_check_warning": " | ".join(warnings) if warnings else None,
            }
        )

        # 4) Ek dosyalar + PaddleOCR + sha256 tekilleştirme (UC-08)
        attachment_texts, att_warnings = self._process_attachments(user_id, msg["id"], req.attachments)
        warnings.extend(att_warnings)
        if warnings:
            self.db.execute("UPDATE messages SET manual_check_warning = ? WHERE id = ?", (" | ".join(warnings), msg["id"]))

        # 5) Arşiv klasörü, bülten ve OOO hızlı kontrolü
        if tr_fold(req.folder) in {"archive", "arsiv", "tamamlandi", "completed", "closed"} and profile.get("archive_folders_mean_closed", True):
            return {"status": "archived_closed", "message_id": msg["id"]}
        if cleaned.is_newsletter:
            return {"status": "filtered_newsletter", "message_id": msg["id"]}
        if cleaned.is_ooo:
            self._handle_ooo(user_id, msg, cleaned.ooo_delegate)
            return {"status": "ooo_recorded", "message_id": msg["id"], "delegate": cleaned.ooo_delegate}

        # 6) Semantik Analiz — Azure GPT-5.4 (birincil) veya çevrimdışı yedek
        combined_text = cleaned.body_clean + ("\n\n" + "\n\n".join(attachment_texts) if attachment_texts else "")
        all_cases = self.cases.list(user_id, status="ACTIVE") + self.cases.list(user_id, status="DORMANT")
        analysis = await self.analyzer.analyze(
            user_id=user_id,
            user=user,
            profile=profile,
            msg=msg,
            combined_text=combined_text,
            all_cases=all_cases,
        )

        if analysis.is_newsletter:
            return {"status": "filtered_newsletter", "message_id": msg["id"], "analyzed_by": analysis.analyzed_by}
        if analysis.is_ooo:
            self._handle_ooo(user_id, msg, analysis.ooo_delegate)
            return {"status": "ooo_recorded", "message_id": msg["id"], "delegate": analysis.ooo_delegate}

        # 7) Çıkarılan her konu için Vaka, Aksiyon ve Uyarıları kalıcılaştır
        created_cases: list[str] = []
        created_actions: list[str] = []
        created_alerts: list[str] = []
        sent_dt = parse_iso(req.sent_at)

        for topic in analysis.topics:
            case = self._upsert_case(user_id=user_id, msg=msg, topic=topic, warnings=warnings)
            created_cases.append(case["id"])
            self.cases.link_message(user_id=user_id, case_id=case["id"], message_id=msg["id"], link_reason=topic.link_reason)
            act_ids, alrt_ids = self._apply_actions_and_alerts(
                user_id=user_id, profile=profile, msg=msg, case=case, topic=topic, sent_dt=sent_dt
            )
            created_actions.extend(act_ids)
            created_alerts.extend(alrt_ids)

        # 8) Kişisel Muhatap Notu (UC-23)
        if analysis.counterparty_note and analysis.counterparty_note.insight_text and created_cases:
            primary_case = self.cases.get(user_id, created_cases[0])
            if primary_case and primary_case["account_key"] != "internal":
                self.notes.create_note(
                    {
                        "user_id": user_id,
                        "account_key": primary_case["account_key"],
                        "contact_email": msg["sender_email"] if msg["direction"] == "INBOUND" else None,
                        "category": analysis.counterparty_note.category,
                        "insight_text": analysis.counterparty_note.insight_text,
                        "source_message_id": msg["id"],
                        "source_date": msg["sent_at"],
                        "source_quote": analysis.counterparty_note.source_quote or cleaned.body_clean[:220],
                    }
                )

        return {
            "status": "processed",
            "analyzed_by": analysis.analyzed_by,
            "message_id": msg["id"],
            "case_ids": created_cases,
            "action_ids": created_actions,
            "alert_ids": created_alerts,
            "warnings": warnings,
        }

    def _process_attachments(self, user_id: str, message_id: str, attachments: list) -> tuple[list[str], list[str]]:
        texts: list[str] = []
        warnings: list[str] = []
        for att in attachments:
            raw_bytes = base64.b64decode(att.content_base64) if att.content_base64 else (att.text_override or "").encode("utf-8")
            digest = compute_sha256(raw_bytes)
            cached = self.messages.find_attachment_by_hash(user_id, digest)
            if cached:
                self.messages.insert_attachment(
                    {
                        "user_id": user_id, "message_id": message_id, "file_name": att.filename,
                        "file_type": cached["file_type"], "mime_type": att.content_type,
                        "storage_path": cached["storage_path"], "sha256_hash": digest,
                        "byte_size": len(raw_bytes), "status": "DEDUP_REUSED",
                        "ocr_used": cached["ocr_used"], "ocr_confidence": cached["ocr_confidence"],
                        "extracted_text": cached["extracted_text"], "metadata": {"dedup_from": cached["id"]},
                    }
                )
                continue

            if att.text_override is not None and not att.content_base64:
                is_scan = "taranmis" in tr_fold(att.filename) or "scan" in tr_fold(att.filename)
                self.messages.insert_attachment(
                    {
                        "user_id": user_id, "message_id": message_id, "file_name": att.filename,
                        "file_type": "pdf" if att.filename.lower().endswith(".pdf") else "text",
                        "mime_type": att.content_type, "sha256_hash": digest, "byte_size": len(raw_bytes),
                        "status": "PROCESSED", "ocr_used": is_scan, "ocr_confidence": 0.94 if is_scan else None,
                        "extracted_text": att.text_override, "metadata": {"method": "paddleocr" if is_scan else "text_override"},
                    }
                )
                if att.text_override.strip():
                    texts.append(f"[Ek: {att.filename}]\n{att.text_override.strip()}")
                continue

            ext = extract_attachment(att.filename, raw_bytes, att.content_type, is_inline=att.is_inline)
            storage_path = self._store_binary(user_id, digest, att.filename, raw_bytes) if ext.status != "SKIPPED" else None
            self.messages.insert_attachment(
                {
                    "user_id": user_id, "message_id": message_id, "file_name": ext.filename,
                    "file_type": ext.file_type, "mime_type": att.content_type, "storage_path": storage_path,
                    "sha256_hash": ext.sha256_hash, "byte_size": ext.byte_size, "status": ext.status,
                    "ocr_used": ext.ocr_used, "ocr_confidence": ext.ocr_confidence,
                    "extracted_text": ext.extracted_text, "metadata": ext.metadata,
                }
            )
            if ext.warning:
                warnings.append(ext.warning)
            if ext.has_text:
                texts.append(f"[Ek: {ext.filename}]\n{ext.extracted_text}")
        return texts, warnings

    def _store_binary(self, user_id: str, digest: str, filename: str, content: bytes) -> str:
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)[:80]
        dest = Path(settings.ATTACHMENT_STORE_PATH) / user_id / f"{digest[:16]}_{safe}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(content)
        return str(dest)

    def _handle_ooo(self, user_id: str, msg: dict[str, Any], delegate: str | None) -> None:
        cases = self.cases.find_by_conversation(user_id, msg.get("conversation_id") or "")
        if not cases:
            for act in self.actions.list(user_id, states=["OPEN", "ACKNOWLEDGED_IN_PROGRESS"]):
                if msg["sender_email"] and msg["sender_email"] in tr_fold(act["waiting_on"]):
                    c = self.cases.get(user_id, act["case_id"])
                    if c:
                        cases.append(c)
        for c in cases:
            reason = f"Out of Office bildirimi (Vekil: {delegate})" if delegate else "Out of Office bildirimi"
            self.cases.link_message(user_id=user_id, case_id=c["id"], message_id=msg["id"], link_reason=reason)
            note = f"{msg['sender']} ofis dışında" + (f" (Vekil: {delegate})" if delegate else "")
            self.cases.update(user_id, c["id"], {"summary": (c["summary"] + f"\n[Bilgi] {note}").strip()})

    def _upsert_case(self, *, user_id: str, msg: dict[str, Any], topic: TopicAnalysis, warnings: list[str]) -> dict[str, Any]:
        reasons = self._priority_reasons(topic)
        score = self._priority_score(topic)
        if topic.matched_case_id:
            existing = self.cases.get(user_id, topic.matched_case_id)
            if existing:
                patch: dict[str, Any] = {
                    "extracted_codes": sorted(set(existing["extracted_codes"]) | set(topic.codes)),
                    "priority_reasons": list(dict.fromkeys(existing["priority_reasons"] + reasons)),
                    "priority_score": max(existing["priority_score"], score),
                    "urgency": self._max_urgency(existing["urgency"], topic.urgency),
                    "status": "ACTIVE" if existing["status"] == "DORMANT" else existing["status"],
                    "last_activity_at": max(existing["last_activity_at"], msg["sent_at"]),
                    "summary": (existing["summary"] + f"\n• [{msg['sent_at'][:10]}] {topic.source_quote[:160]}").strip(),
                }
                if warnings:
                    patch["has_manual_check_warning"] = True
                    patch["manual_check_note"] = " | ".join(warnings)
                return self.cases.update(user_id, existing["id"], patch)  # type: ignore[return-value]

        return self.cases.create(
            {
                "user_id": user_id,
                "account_key": topic.account_key,
                "account_display": topic.account_display,
                "counterparty_type": topic.counterparty_type,
                "title": topic.case_title,
                "summary": f"• [{msg['sent_at'][:10]}] {topic.source_quote[:200]}",
                "extracted_codes": topic.codes,
                "status": "ACTIVE",
                "priority_score": score,
                "urgency": topic.urgency,
                "priority_reasons": reasons,
                "has_manual_check_warning": bool(warnings),
                "manual_check_note": " | ".join(warnings) if warnings else None,
                "last_activity_at": msg["sent_at"],
            }
        )

    def _apply_actions_and_alerts(
        self,
        *,
        user_id: str,
        profile: dict[str, Any],
        msg: dict[str, Any],
        case: dict[str, Any],
        topic: TopicAnalysis,
        sent_dt: datetime,
    ) -> tuple[list[str], list[str]]:
        action_ids: list[str] = []
        alert_ids: list[str] = []
        open_actions = self.actions.list(
            user_id, case_id=case["id"], states=["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER"]
        )

        # 1) Aksiyon gerektirmeyen durumlar (CC risk notu veya kapanış yanıtı)
        if not topic.requires_action:
            if topic.is_info_risk:
                alrt = self.alerts.create(
                    {
                        "user_id": user_id, "case_id": case["id"], "source_message_id": msg["id"],
                        "source_quote": topic.source_quote, "alert_kind": "INFO_RISK", "severity": "HIGH",
                        "title": f"CC Risk Notu: {case['title']}",
                        "reason": "CC satırında yer aldığınız aktif vakada gecikme/risk sinyali tespit edildi (görev açılmadı).",
                        "is_red_line": False, "created_at": msg["sent_at"],
                    }
                )
                alert_ids.append(alrt["id"])
            elif topic.closes_action and open_actions:
                target = self._resolve_target_action(open_actions, topic, msg)
                if target:
                    self.actions.update(
                        user_id, target["id"],
                        {"state": "CLOSED", "closed_at": msg["sent_at"], "closed_reason": f"E-posta yanıtıyla kapandı ({msg['id']})"},
                    )
                    self.alerts.resolve_for_action(user_id, target["id"])
            return action_ids, alert_ids

        # 2) Ara Yanıt ("Aldık, bakıyoruz") — kapatmaz, ACKNOWLEDGED_IN_PROGRESS yapar (UC-17)
        if topic.is_interim_reply and open_actions:
            target = self._resolve_target_action(open_actions, topic, msg) or open_actions[0]
            patch: dict[str, Any] = {"state": "ACKNOWLEDGED_IN_PROGRESS"}
            if topic.explicit_deadline_iso:
                dl_dt = parse_iso(topic.explicit_deadline_iso)
                patch.update(
                    {
                        "deadline_at": dl_dt.isoformat(),
                        "deadline_source": "EXPLICIT",
                        "checkpoint_stage": 0,
                        "next_check_at": compute_next_checkpoint(sent_dt, dl_dt, stage=0).isoformat(),
                    }
                )
            self.actions.update(user_id, target["id"], patch)
            action_ids.append(target["id"])
            return action_ids, alert_ids

        # 3) Kullanıcının dış muhataba yanıtı -> benden beklenen önceki müşteri talebini kapatır
        if msg["direction"] == "OUTBOUND" and topic.ball_in_court != "ME" and msg["counterparty_type"] != "INTERNAL":
            for act in open_actions:
                if act["ball_in_court"] == "ME" and act["action_type"] == "CUSTOMER_REQUEST":
                    self.actions.update(
                        user_id, act["id"],
                        {"state": "CLOSED", "closed_at": msg["sent_at"], "closed_reason": "Kullanıcı yanıt gönderdi"},
                    )
                    self.alerts.resolve_for_action(user_id, act["id"])

        # 4) Yeni Aksiyon Maddesi oluştur
        if topic.explicit_deadline_iso:
            deadline_dt = parse_iso(topic.explicit_deadline_iso)
            dl_source = "EXPLICIT"
        else:
            sla_hours = self._default_sla_hours(profile, topic)
            deadline_dt = add_working_hours(
                sent_dt, sla_hours,
                work_start=profile["work_start_hour"], work_end=profile["work_end_hour"], work_days=profile["work_days"],
            )
            dl_source = "DEFAULT_SLA"

        is_red_line = bool(topic.is_vip or topic.dissatisfaction or topic.is_data_request or topic.high_volume_or_quality)
        act = self.actions.create(
            {
                "user_id": user_id, "case_id": case["id"], "source_message_id": msg["id"],
                "source_quote": topic.source_quote, "description": topic.action_description or case["title"],
                "action_type": topic.action_type, "ball_in_court": topic.ball_in_court,
                "waiting_on": topic.waiting_on, "urgency": topic.urgency, "is_red_line": is_red_line,
                "start_at": msg["sent_at"], "deadline_at": deadline_dt.isoformat(),
                "deadline_source": dl_source, "state": "OPEN", "checkpoint_stage": 0,
                "next_check_at": compute_next_checkpoint(sent_dt, deadline_dt, stage=0).isoformat(),
            }
        )
        action_ids.append(act["id"])

        # 5) Kırmızı çizgi / anlık öncelik uyarıları
        if msg["direction"] == "INBOUND":
            alrt = self._maybe_create_inbound_alert(user_id, msg, case, act, topic)
            if alrt:
                alert_ids.append(alrt["id"])

        return action_ids, alert_ids

    def _maybe_create_inbound_alert(
        self, user_id: str, msg: dict[str, Any], case: dict[str, Any], act: dict[str, Any], topic: TopicAnalysis
    ) -> dict[str, Any] | None:
        base = {
            "user_id": user_id, "case_id": case["id"], "action_item_id": act["id"],
            "source_message_id": msg["id"], "source_quote": topic.source_quote,
            "is_red_line": True, "created_at": msg["sent_at"],
        }
        if topic.dissatisfaction:
            return self.alerts.create({
                **base, "alert_kind": "DISSATISFACTION_RISK", "severity": "CRITICAL",
                "title": f"Memnuniyetsizlik / Şikayet Riski: {case['account_display']}",
                "reason": f"E-postada memnuniyetsizlik sinyali yakalandı: \"{topic.source_quote[:140]}\"",
            })
        if topic.is_data_request:
            return self.alerts.create({
                **base, "alert_kind": "SAME_DAY_DATA_REQUEST", "severity": "HIGH",
                "title": f"Aynı Gün Veri Talebi: {case['title']}",
                "reason": "Maliyet / sipariş adedi / sistem verisi talebi aynı gün yanıt hedefiyle işaretlendi.",
            })
        if topic.is_vip or topic.high_volume_or_quality:
            return self.alerts.create({
                **base, "alert_kind": "VIP_PRIORITY", "severity": "CRITICAL" if topic.is_vip else "HIGH",
                "title": f"Öncelikli Talep: {case['account_display']}",
                "reason": ", ".join(self._priority_reasons(topic)) or "Yüksek öncelikli müşteri talebi",
            })
        if topic.is_risk_delay:
            return self.alerts.create({
                **base, "alert_kind": "PRODUCTION_DELAY_RISK", "severity": "CRITICAL",
                "title": f"Üretim / Termin Gecikme Riski: {case['title']}",
                "reason": f"İç birimden gecikme/arıza bildirimi geldi: \"{topic.source_quote[:140]}\"",
            })
        return None

    @staticmethod
    def _resolve_target_action(open_actions: list[dict[str, Any]], topic: TopicAnalysis, msg: dict[str, Any]) -> dict[str, Any] | None:
        if topic.matched_action_id:
            direct = next((a for a in open_actions if a["id"] == topic.matched_action_id), None)
            if direct:
                return direct
        text_tokens = set(re.findall(r"[a-z0-9]{4,}", tr_fold(f"{msg['subject']} {topic.source_quote}")))
        best, best_score = None, -1
        for act in open_actions:
            s = (3 if msg["direction"] == "INBOUND" and act["ball_in_court"] in {"INTERNAL", "EXTERNAL"} else 0)
            s += len(text_tokens & set(re.findall(r"[a-z0-9]{4,}", tr_fold(act["description"]))))
            if s > best_score:
                best, best_score = act, s
        return best

    @staticmethod
    def _default_sla_hours(profile: dict[str, Any], topic: TopicAnalysis) -> int:
        if topic.is_data_request or topic.action_type == "DATA_REQUEST":
            return int(profile["sla_data_request_hours"])
        if topic.is_vip and topic.ball_in_court == "ME":
            return int(profile["sla_vip_ack_hours"])
        if topic.ball_in_court in {"INTERNAL", "EXTERNAL"}:
            return int(profile["sla_internal_followup_hours"])
        return 16

    @staticmethod
    def _priority_reasons(topic: TopicAnalysis) -> list[str]:
        out: list[str] = []
        if topic.is_vip:
            out.append("VIP Müşteri")
        if topic.dissatisfaction:
            out.append("Memnuniyetsizlik / Şikayet Sinyali")
        if topic.high_volume_or_quality:
            out.append("Yüksek Hacim / Özel Kalite Gereksinimi")
        if topic.is_data_request:
            out.append("Aynı Gün Veri Talebi")
        if topic.is_risk_delay:
            out.append("Üretim / Termin Gecikme Riski")
        return out

    @staticmethod
    def _priority_score(topic: TopicAnalysis) -> int:
        score = 40 + (30 if topic.is_vip else 0) + (30 if topic.dissatisfaction else 0)
        score += (15 if topic.high_volume_or_quality else 0) + (15 if topic.is_data_request else 0) + (20 if topic.is_risk_delay else 0)
        return 20 if topic.urgency == "LOW" else min(score, 100)

    @staticmethod
    def _max_urgency(a: str, b: str) -> str:
        order = {"LOW": 0, "NORMAL": 1, "HIGH": 2, "CRITICAL": 3}
        return a if order.get(a, 1) >= order.get(b, 1) else b
