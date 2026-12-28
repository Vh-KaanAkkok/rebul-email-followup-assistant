"""Doğal Dille Anlık Sorgulama ve E-posta Dışı Durum Güncelleme Sohbet Servisi (UC-20, UC-21).

- "Bugün benden beklenen acil bir şey var mı?", "Zara PO-4012'de son durum ne?",
  "Fabrikadan beklediğim hangi işler gecikti?" gibi soruları yalnızca DB verisiyle ve kaynaklı yanıtlar.
- "Bu iş iptal oldu", "Ahmet'le telefonda hallettik, tamamlandı", "Teslimat haftaya Salı'ya ertelendi"
  gibi e-posta dışı güncellemeleri uygular; birden fazla açık Vaka eşleşiyorsa yanlış işi kapatmak yerine
  tek soruda netleştirme ister!
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from src.ai.prompts import CHAT_ANSWER_SYSTEM
from src.ai.provider import get_llm_provider
from src.core.textfold import tr_fold
from src.db.connection import DBConnection
from src.repositories.action_repository import ActionRepository
from src.repositories.alert_repository import AlertRepository
from src.repositories.case_repository import CaseRepository
from src.repositories.chat_repository import ChatRepository
from src.repositories.note_repository import NoteRepository
from src.services.briefing_service import BriefingService
from src.ai.heuristic_analyzer import extract_codes as _extract_codes, extract_explicit_deadline as _extract_explicit_deadline
from src.services.sla_engine import parse_iso

_CANCEL_RE = re.compile(r"(iptal\s+oldu|iptal\s+et|vazge[çc]ildi|cancelled|canceled)", re.IGNORECASE)
_COMPLETE_RE = re.compile(r"(hallettik|halloldu|tamamland[ıi]|kapand[ıi]|kapat|telefonda\s+[çc][öo]zd[üu]k|teams['’]?te\s+[çc][öo]zd[üu]k|bitirdik|done|completed)", re.IGNORECASE)
_POSTPONE_RE = re.compile(r"(ertelendi|ertele|ötelendi|otelendi|postponed|reschedul|haftaya|sonraya)", re.IGNORECASE)
_URGENT_QUERY_RE = re.compile(r"(bug[üu]n.*acil|benden\s+beklenen|acil\s+bir\s+[şs]ey|what.*urgent|today.*urgent)", re.IGNORECASE)
_WAITING_QUERY_RE = re.compile(r"(gecikti|sessiz|bekledi[ğg]im|fabrika|planlama|i[çc]\s+birim|waiting|overdue|delayed)", re.IGNORECASE)


class ChatService:
    def __init__(self, db: DBConnection) -> None:
        self.chat = ChatRepository(db)
        self.cases = CaseRepository(db)
        self.actions = ActionRepository(db)
        self.notes = NoteRepository(db)
        self.alerts = AlertRepository(db)
        self.briefing = BriefingService(db)

    async def handle_message(
        self,
        user_id: str,
        *,
        message: str,
        case_id: str | None = None,
        as_of: str | None = None,
        confirm_action_id: str | None = None,
    ) -> dict[str, Any]:
        self.chat.add(user_id=user_id, role="user", content=message)
        now_dt = parse_iso(as_of) if as_of else datetime.now(timezone.utc)
        now_str = now_dt.replace(microsecond=0).isoformat()

        # 1) Belirsizlik sonrası doğrudan onay (confirm_action_id veya önceki netleştirme yanıtı)
        if confirm_action_id:
            return self._apply_off_email_update(
                user_id=user_id,
                message=message,
                case_ids=[confirm_action_id],
                now_dt=now_dt,
                is_cancel=bool(_CANCEL_RE.search(message)),
                is_postpone=bool(_POSTPONE_RE.search(message)),
            )

        # 2) E-posta dışı durum güncelleme niyeti (UC-20)
        is_cancel = bool(_CANCEL_RE.search(message))
        is_complete = bool(_COMPLETE_RE.search(message))
        is_postpone = bool(_POSTPONE_RE.search(message))

        if is_cancel or is_complete or is_postpone:
            matched_cases = self._find_target_cases_for_update(user_id, message=message, explicit_case_id=case_id, as_of=now_str)
            if len(matched_cases) == 1:
                return self._apply_off_email_update(
                    user_id=user_id,
                    message=message,
                    case_ids=[matched_cases[0]["id"]],
                    now_dt=now_dt,
                    is_cancel=is_cancel,
                    is_postpone=is_postpone,
                )
            if len(matched_cases) > 1:
                # Yanlış işi kapatma -> tek soruda netleştir (UC-20)
                options = [{"case_id": c["id"], "title": c["title"], "account": c["account_display"]} for c in matched_cases[:5]]
                opts_text = "\n".join(f"- **{o['title']}**" for o in options)
                reply = f"Birden fazla açık İş Vakası eşleşti; yanlış işi kapatmamak için hangisini kastettiğinizi seçer misiniz?\n{opts_text}"
                return self.chat.add(
                    user_id=user_id,
                    role="assistant",
                    content=reply,
                    pending_clarification={
                        "intent": "CANCEL" if is_cancel else ("POSTPONE" if is_postpone else "COMPLETE"),
                        "original_message": message,
                        "options": options,
                    },
                )
            reply = "Güncellenecek açık bir İş Vakası bulunamadı. Lütfen müşteri veya sipariş kodunu (örn. PO-4012) belirtin."
            return self.chat.add(user_id=user_id, role="assistant", content=reply)

        # 3) Anlık Sorgulama (UC-21) — DB ve Brifing ile %100 tutarlı
        brf = self.briefing.generate_briefing(user_id, period="MORNING", as_of=now_str, save=False)["content"]

        if _URGENT_QUERY_RE.search(message):
            urgents = brf["urgent_risks"]
            mine = brf["expected_from_me"]
            citations: list[dict[str, Any]] = []
            if not urgents and not mine:
                reply = "Şu an sizden beklenen acil bir aksiyon veya aktif risk uyarısı bulunmuyor."
            else:
                lines = [f"Bugün dikkat gerektiren **{len(urgents)} acil risk** ve **{len(mine)} sizden beklenen aksiyon** var:"]
                for u in urgents[:5]:
                    lines.append(f"• **[ACİL]** {u['title']} — {u['reason']}")
                    citations.append({"message_id": u["source_message_id"], "case_id": u["case_id"], "quote": u["source_quote"]})
                for m_act in mine[:5]:
                    if not any(c["case_id"] == m_act["case_id"] for c in citations):
                        lines.append(f"• **[Benden Beklenen]** {m_act['case_title']} (Hedef: {m_act['deadline_at'][:16].replace('T', ' ')})")
                        citations.append({"message_id": m_act["source_message_id"], "case_id": m_act["case_id"], "quote": m_act["source_quote"]})
                reply = "\n".join(lines)
            return self.chat.add(user_id=user_id, role="assistant", content=reply, citations=citations)

        if _WAITING_QUERY_RE.search(message):
            waiting = brf["waiting_on_others"]
            citations = []
            if not waiting:
                reply = "Şu an iç birimlerden veya karşı taraftan gecikmiş/bekleyen açık bir takip bulunmuyor."
            else:
                lines = [f"Karşı taraftan yanıt beklenen **{len(waiting)} açık takip** var:"]
                for w in waiting[:6]:
                    lines.append(
                        f"• **{w['case_title']}** — Beklenen: {w['waiting_on'] or w['ball_in_court']} | "
                        f"Durum: {w.get('silence_label', w['state'])} (Aşama {w['checkpoint_stage']}/3)"
                    )
                    citations.append({"message_id": w["source_message_id"], "case_id": w["case_id"], "quote": w["source_quote"]})
                reply = "\n".join(lines)
            return self.chat.add(user_id=user_id, role="assistant", content=reply, citations=citations)

        # Belirli bir Vaka / Müşteri / PO sorgusu
        matched_cases = self._search_cases(user_id, message=message, explicit_case_id=case_id, as_of=now_str)
        if not matched_cases:
            reply = "Bu konuda e-postalarınızda kayıt bulunamadı."
            return self.chat.add(user_id=user_id, role="assistant", content=reply)

        c = matched_cases[0]
        c_msgs = self.cases.list_messages(user_id, c["id"], as_of=now_str)
        c_actions = self.actions.list(user_id, case_id=c["id"], as_of=now_str)
        c_notes = self.notes.list_notes(user_id, account_key=c["account_key"], as_of=now_str)
        citations = [
            {"message_id": m["id"], "case_id": c["id"], "quote": m["body_clean"][:160]}
            for m in c_msgs[-3:]
        ]

        # Azure GPT-5.4 aktifse yalnızca bu grounded bağlamla özetle
        provider = get_llm_provider()
        if provider.name != "heuristic-fallback":
            ctx = {
                "question": message,
                "case": c,
                "actions": c_actions,
                "recent_messages": [{"sent_at": m["sent_at"], "sender": m["sender"], "body": m["body_clean"][:500]} for m in c_msgs[-5:]],
                "counterparty_notes": [n["insight_text"] for n in c_notes[:3]],
            }
            llm_reply = await provider.generate_text(system=CHAT_ANSWER_SYSTEM, user=json.dumps(ctx, ensure_ascii=False, default=lambda o: o.model_dump() if hasattr(o, "model_dump") else str(o)))
            if llm_reply:
                return self.chat.add(user_id=user_id, role="assistant", content=llm_reply.strip(), citations=citations)

        open_a = [a for a in c_actions if a["state"] != "CLOSED"]
        lines = [
            f"**{c['title']}** (Durum: `{c['status']}` | Öncelik: {c['priority_score']}/100)",
            f"Son aktivite: {c['last_activity_at'][:16].replace('T', ' ')}",
        ]
        if open_a:
            lines.append("Açık aksiyonlar:")
            for a in open_a[:4]:
                lines.append(f"• {a['description'][:120]} — Top: {a['ball_in_court']}, Durum: {a['state']}")
        else:
            lines.append("Bu vakada açık bekleyen aksiyon yok.")
        if c_notes:
            lines.append(f"Muhatap Notu: {c_notes[0]['insight_text']}")
        return self.chat.add(user_id=user_id, role="assistant", content="\n".join(lines), citations=citations)

    def _find_target_cases_for_update(
        self,
        user_id: str,
        *,
        message: str,
        explicit_case_id: str | None,
        as_of: str,
    ) -> list[dict[str, Any]]:
        if explicit_case_id:
            c = self.cases.get(user_id, explicit_case_id)
            return [c] if c else []
        return self._search_cases(user_id, message=message, explicit_case_id=None, as_of=as_of, active_only=True)

    def _search_cases(
        self,
        user_id: str,
        *,
        message: str,
        explicit_case_id: str | None,
        as_of: str,
        active_only: bool = False,
    ) -> list[dict[str, Any]]:
        if explicit_case_id:
            c = self.cases.get(user_id, explicit_case_id)
            return [c] if c else []

        cases = self.cases.list(user_id, status="ACTIVE" if active_only else None, as_of=as_of)
        codes = _extract_codes(message)
        if codes:
            code_set = set(codes)
            by_code = [c for c in cases if code_set & set(c["extracted_codes"])]
            if by_code:
                return by_code

        fold = tr_fold(message)
        q_tokens = {
            w for w in re.findall(r"[a-z0-9]{3,}", fold)
            if w not in {"iptal", "oldu", "tamamlandi", "hallettik", "telefonda", "durum", "nedir", "ertelendi", "haftaya", "sali", "carsamba", "persembe", "cuma", "bunu", "konu", "vaka", "son", "kapat"}
        }
        # "M&S" özel kısa ad desteği
        if "m&s" in fold:
            q_tokens.add("marks")

        scored: list[tuple[int, dict[str, Any]]] = []
        for c in cases:
            hay = tr_fold(f"{c['account_key']} {c['account_display']} {c['title']} {' '.join(c['extracted_codes'])}")
            hits = sum(1 for t in q_tokens if t in hay)
            if hits > 0:
                scored.append((hits, c))
        scored.sort(key=lambda x: -x[0])
        if not scored:
            return []
        top_score = scored[0][0]
        return [c for s, c in scored if s == top_score]

    def _apply_off_email_update(
        self,
        *,
        user_id: str,
        message: str,
        case_ids: list[str],
        now_dt: datetime,
        is_cancel: bool,
        is_postpone: bool,
    ) -> dict[str, Any]:
        cid = case_ids[0]
        case = self.cases.get(user_id, cid)
        if not case:
            return self.chat.add(user_id=user_id, role="assistant", content="İlgili İş Vakası bulunamadı.")

        now_str = now_dt.replace(microsecond=0).isoformat()
        open_actions = self.actions.list(user_id, case_id=cid, states=["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER"])

        if is_postpone:
            new_dl = _extract_explicit_deadline(message, now_dt) or (now_dt + timedelta(days=5))
            for a in open_actions:
                self.actions.update(
                    user_id,
                    a["id"],
                    {
                        "deadline_at": new_dl.isoformat(),
                        "deadline_source": "EXPLICIT",
                        "checkpoint_stage": 0,
                        "state": "OPEN",
                    },
                )
            self.alerts.resolve_for_case(user_id, cid, status="RESOLVED")
            reply = (
                f"**{case['title']}** için hedef tarih kullanıcı beyanıyla (e-posta dışı) "
                f"**{new_dl.strftime('%d.%m.%Y %H:%M')}** olarak güncellendi. Uyarı sayaçları yeni tarihe göre sıfırlandı."
            )
            return self.chat.add(user_id=user_id, role="assistant", content=reply)

        reason = (
            f"Kullanıcı beyanı (e-posta dışı iptal): {message[:120]}"
            if is_cancel
            else f"Kullanıcı beyanı (e-posta dışı tamamlandı): {message[:120]}"
        )
        for a in open_actions:
            self.actions.update(
                user_id,
                a["id"],
                {"state": "CLOSED", "closed_at": now_str, "closed_reason": reason},
            )
        self.cases.update(user_id, cid, {"status": "CLOSED", "closed_reason": reason})
        self.alerts.resolve_for_case(user_id, cid, status="RESOLVED")

        label = "iptal edildi ve kapatıldı" if is_cancel else "tamamlandı olarak kapatıldı"
        reply = (
            f"**{case['title']}** kullanıcı beyanıyla (e-posta dışı) **{label}**. "
            f"Sonraki brifing ve hatırlatmalarda tekrar karşınıza çıkmayacak."
        )
        return self.chat.add(user_id=user_id, role="assistant", content=reply)
