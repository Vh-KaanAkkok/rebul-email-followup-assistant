"""LLM-öncelikli E-posta Anlama Servisi (Azure GPT-5.4 birincil, deterministik yedek çevrimdışı).

Akış:
1. Azure GPT-5.4 yapılandırılmışsa e-posta + ek metinleri + açık/uyuyan Vakalar ve açık
   Aksiyon Maddeleri + kullanıcı profili tek bir yapısal JSON çağrısıyla analiz edilir.
2. Çıktı `MailAnalysisResult` (Pydantic) ile doğrulanır; ardından yalnızca kullanıcının
   VIP listesi ve geri bildirim kuralları deterministik olarak uygulanır (sıfır sabit marka!).
3. Yalnızca `LLM_PROVIDER=heuristic` (test/çevrimdışı) veya Azure erişilemezse yedek çalışır.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from src.ai.heuristic_analyzer import heuristic_analyze_email
from src.ai.heuristic_analyzer import resolve_explicit_deadline
from src.ai.prompts import MAIL_ANALYSIS_SYSTEM
from src.ai.provider import get_llm_provider
from src.core.config import settings
from src.core.textfold import tr_fold
from src.db.connection import DBConnection
from src.repositories.action_repository import ActionRepository
from src.repositories.case_repository import CaseRepository
from src.domain.analysis_models import MailAnalysisResult

logger = logging.getLogger(__name__)


def _normalize_key(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", tr_fold(val)).strip("_") or "internal"


def _matches_vip(account_key: str, account_display: str, sender_domain: str, vip_accounts: list[str]) -> bool:
    acc_norm = _normalize_key(account_key)
    disp_fold = tr_fold(account_display)
    dom_fold = tr_fold(sender_domain)
    for vip in vip_accounts:
        vf = tr_fold(vip).strip()
        if not vf:
            continue
        v_norm = _normalize_key(vf)
        if acc_norm == v_norm or vf in disp_fold or (dom_fold and v_norm.replace("_", "") in dom_fold.replace("-", "")):
            return True
    return False


class MailAnalyzer:
    def __init__(self, db: DBConnection) -> None:
        self.cases = CaseRepository(db)
        self.actions = ActionRepository(db)

    async def analyze(
        self,
        *,
        user_id: str,
        user: dict[str, Any] | None,
        profile: dict[str, Any],
        msg: dict[str, Any],
        combined_text: str,
        all_cases: list[dict[str, Any]],
    ) -> MailAnalysisResult:
        provider = get_llm_provider()
        result: MailAnalysisResult | None = None

        if provider.name != "heuristic-fallback":
            result = await self._analyze_with_llm(
                provider=provider,
                user_id=user_id,
                user=user,
                profile=profile,
                msg=msg,
                combined_text=combined_text,
                all_cases=all_cases,
            )

        if result is None:
            conv_cases = self.cases.find_by_conversation(user_id, msg.get("conversation_id") or "")
            result = heuristic_analyze_email(
                profile=profile,
                msg=msg,
                combined_text=combined_text,
                all_cases=all_cases,
                conversation_case_ids=[c["id"] for c in conv_cases],
            )

        return self._apply_user_policies(result=result, profile=profile, msg=msg)

    async def _analyze_with_llm(
        self,
        *,
        provider: Any,
        user_id: str,
        user: dict[str, Any] | None,
        profile: dict[str, Any],
        msg: dict[str, Any],
        combined_text: str,
        all_cases: list[dict[str, Any]],
    ) -> MailAnalysisResult | None:
        # Her açık/uyuyan Vaka ile birlikte açık Aksiyon Maddelerini de LLM'e ver ki
        # hangi alt aksiyona yanıt / ara yanıt / kapanış geldiğini doğru bilsin!
        compact_cases = []
        for c in all_cases[:35]:
            open_acts = self.actions.list(
                user_id, case_id=c["id"], states=["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER"]
            )
            compact_cases.append(
                {
                    "id": c["id"],
                    "account_key": c["account_key"],
                    "account_display": c["account_display"],
                    "title": c["title"],
                    "codes": c["extracted_codes"],
                    "status": c["status"],
                    "open_actions": [
                        {
                            "id": a["id"],
                            "description": a["description"][:140],
                            "ball_in_court": a["ball_in_court"],
                            "state": a["state"],
                        }
                        for a in open_acts[:5]
                    ],
                }
            )

        payload = {
            "user_email": profile["user_email"],
            "role_profile": (user or {}).get("role_profile", "SALES"),
            "vip_accounts": profile["vip_accounts"],
            "priority_internal_contacts": profile.get("priority_internal_contacts", []),
            "user_feedback_rules": profile.get("feedback_rules", []),
            "direction": msg["direction"],
            "recipient_role": msg["recipient_role"],
            "user_timezone": settings.TIMEZONE,
            "sender": msg["sender"],
            "to": msg["to_recipients"],
            "cc": msg["cc_recipients"],
            "sent_at": msg["sent_at"],
            "subject": msg["subject"],
            "body_and_attachments": combined_text[:10000],
            "active_cases": compact_cases,
        }
        raw = await provider.generate_json(
            system=MAIL_ANALYSIS_SYSTEM,
            user=json.dumps(payload, ensure_ascii=False),
        )
        if not raw:
            return None
        try:
            parsed = MailAnalysisResult.model_validate({**raw, "analyzed_by": provider.name})
            for topic in parsed.topics:
                components = topic.explicit_deadline
                topic.explicit_deadline_iso = None
                if components is None:
                    continue
                try:
                    deadline = resolve_explicit_deadline(
                        components,
                        sent_at=msg["sent_at"],
                        timezone_name=settings.TIMEZONE,
                        source_text=f"{msg['subject']}\n{combined_text}",
                    )
                except ValueError as exc:
                    logger.warning("LLM explicit deadline rejected: %s", exc)
                    continue
                topic.explicit_deadline_iso = deadline.isoformat()
            return parsed
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM yapısal analiz çıktısı şemaya uymadı, yedeğe düşülüyor: %s", exc)
            return None

    @staticmethod
    def _apply_user_policies(
        *,
        result: MailAnalysisResult,
        profile: dict[str, Any],
        msg: dict[str, Any],
    ) -> MailAnalysisResult:
        """Kullanıcının VIP listesi ve geri bildirim kurallarını LLM çıktısına deterministik uygular."""
        sender_dom = msg["sender_email"].rsplit("@", 1)[-1] if "@" in msg.get("sender_email", "") else ""
        for t in result.topics:
            t.account_key = _normalize_key(t.account_key)
            t.is_vip = _matches_vip(t.account_key, t.account_display, sender_dom, profile.get("vip_accounts", []))
            if t.action_type == "DATA_REQUEST":
                t.is_data_request = True

            # VIP + benden aksiyon veya memnuniyetsizlik -> kırmızı çizgi CRITICAL
            if t.dissatisfaction or (t.is_vip and (t.ball_in_court == "ME" or t.is_risk_delay or t.high_volume_or_quality)):
                t.urgency = "CRITICAL"
            elif (t.is_data_request or t.high_volume_or_quality or t.is_risk_delay) and t.urgency == "NORMAL":
                t.urgency = "HIGH"

            # Geri bildirim tercih kuralları (UC-25) — kırmızı çizgiyi asla bastırmaz
            for rule in profile.get("feedback_rules", []):
                if _normalize_key(rule.get("account_key", "")) != t.account_key:
                    continue
                if rule.get("effect") == "DEMOTE_URGENCY" and not (t.is_vip or t.dissatisfaction or t.is_data_request):
                    t.urgency = "LOW"
                elif rule.get("effect") == "PROMOTE_URGENCY":
                    t.urgency = "CRITICAL"
        return result
