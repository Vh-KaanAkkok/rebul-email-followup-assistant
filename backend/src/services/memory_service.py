"""Kişisel Muhatap Notları ve Geçmiş Yazışma Sorgusu (ADR-0003 / pazarlama_poc deseni).

Paylaşımlı kurumsal hafıza grafı kurmadan; yalnızca kullanıcının kendi posta kutusu
geçmişine bakıp kaynaklı `Muhatap Notları` tutar ve taslak/sohbet sırasında ilgili
muhatabın geçmiş yazışmalarını sorgular. Kullanıcı düzeltmeleri (`user_verified=True`)
veya silinen notlar (`dismissed=True`) LLM tarafından asla ezilmez (UC-23, UC-25).
"""
from __future__ import annotations

from typing import Any

from src.core.textfold import tr_fold
from src.db.connection import DBConnection
from src.repositories.action_repository import ActionRepository
from src.repositories.alert_repository import AlertRepository
from src.repositories.case_repository import CaseRepository
from src.repositories.message_repository import MessageRepository
from src.repositories.note_repository import NoteRepository
from src.repositories.user_repository import UserRepository


class MemoryService:
    def __init__(self, db: DBConnection) -> None:
        self.messages = MessageRepository(db)
        self.notes = NoteRepository(db)
        self.users = UserRepository(db)
        self.alerts = AlertRepository(db)
        self.cases = CaseRepository(db)
        self.actions = ActionRepository(db)

    def find_past_interactions(
        self,
        user_id: str,
        *,
        account_key: str,
        limit: int = 8,
        as_of: str | None = None,
    ) -> list[dict[str, Any]]:
        """pazarlama_poc `find_similar_briefs` benzeri: ilgili muhatabın geçmiş yazışmalarını getirir."""
        target = tr_fold(account_key).strip()
        if not target or target == "internal":
            return []
        msgs = self.messages.list(user_id, as_of=as_of, limit=500)
        matched = [
            {
                "message_id": m["id"],
                "sent_at": m["sent_at"],
                "direction": m["direction"],
                "sender": m["sender"],
                "subject": m["subject"],
                "excerpt": m["body_clean"][:260],
            }
            for m in msgs
            if tr_fold(m["account_key"]) == target or target in tr_fold(m["subject"])
        ]
        matched.sort(key=lambda x: x["sent_at"], reverse=True)
        return matched[:limit]

    def get_counterparty_context(
        self,
        user_id: str,
        *,
        account_key: str,
        as_of: str | None = None,
    ) -> dict[str, Any]:
        notes = self.notes.list_notes(user_id, account_key=account_key, as_of=as_of)
        past = self.find_past_interactions(user_id, account_key=account_key, limit=5, as_of=as_of)
        return {
            "account_key": tr_fold(account_key).strip(),
            "notes": notes,
            "past_interactions": past,
        }

    def apply_feedback(
        self,
        user_id: str,
        *,
        target_type: str,
        target_id: str,
        feedback_kind: str,
        comment: str | None = None,
    ) -> dict[str, Any]:
        """Tek hamle geri bildirimi kalıcı tercihe dönüştürür (UC-25)."""
        event = self.notes.add_feedback(
            {
                "user_id": user_id,
                "target_type": target_type,
                "target_id": target_id,
                "feedback_kind": feedback_kind,
                "comment": comment,
            }
        )
        profile = self.users.get_profile(user_id)
        rules: list[dict[str, Any]] = list(profile.get("feedback_rules", []))

        if target_type == "NOTE" and feedback_kind == "WRONG_NOTE":
            self.notes.update_note(user_id, target_id, {"dismissed": True, "user_verified": True})
        elif target_type == "ALERT" and feedback_kind == "UNNECESSARY_ALERT":
            alrt = self.alerts.dismiss(user_id, target_id)
            if alrt:
                c = self.cases.get(user_id, alrt["case_id"])
                if c:
                    rules = [r for r in rules if r.get("account_key") != c["account_key"]]
                    rules.append({"account_key": c["account_key"], "effect": "DEMOTE_URGENCY", "comment": comment or "Kullanıcı gereksiz işaretledi"})
                    self.users.update_profile(user_id, {"feedback_rules": rules})
        elif feedback_kind == "MARK_URGENT":
            case_id = target_id
            if target_type == "ACTION_ITEM":
                act = self.actions.get(user_id, target_id)
                if act:
                    self.actions.update(user_id, target_id, {"urgency": "CRITICAL", "is_red_line": True})
                    case_id = act["case_id"]
            c = self.cases.get(user_id, case_id)
            if c:
                self.cases.update(
                    user_id,
                    c["id"],
                    {
                        "urgency": "CRITICAL",
                        "priority_score": 95,
                        "priority_reasons": list(dict.fromkeys(c["priority_reasons"] + ["Kullanıcı Acil İşaretledi"])),
                    },
                )
                rules = [r for r in rules if r.get("account_key") != c["account_key"]]
                rules.append({"account_key": c["account_key"], "effect": "PROMOTE_URGENCY", "comment": comment or "Kullanıcı acil saydı"})
                self.users.update_profile(user_id, {"feedback_rules": rules})

        return {"feedback": event, "rules_count": len(rules)}
