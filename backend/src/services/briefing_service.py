from __future__ import annotations

from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

from src.core.config import settings
from src.core.time_utils import resolve_as_of
from src.db.connection import DBConnection
from src.repositories.action_repository import ActionRepository
from src.repositories.alert_repository import AlertRepository
from src.repositories.briefing_repository import BriefingRepository
from src.repositories.case_repository import CaseRepository
from src.services.sla_engine import SLAEngine, parse_iso


class BriefingService:
    def __init__(self, db: DBConnection) -> None:
        self.cases = CaseRepository(db)
        self.actions = ActionRepository(db)
        self.alerts = AlertRepository(db)
        self.briefings = BriefingRepository(db)
        self.sla = SLAEngine(db)

    def generate_briefing(
        self,
        user_id: str,
        *,
        period: str = "MORNING",
        as_of: str | None = None,
        save: bool = True,
    ) -> dict[str, Any]:
        now_dt = resolve_as_of(as_of)
        now_str = now_dt.replace(microsecond=0).isoformat()
        local_tz = ZoneInfo(settings.TIMEZONE)
        local_now = now_dt.astimezone(local_tz)
        today = local_now.date()
        tomorrow_dt = (local_now + timedelta(days=1)).replace(hour=23, minute=59, second=0, microsecond=0)

        # Deterministik SLA kontrolünü o an için çalıştır
        self.sla.evaluate_user(user_id, as_of=now_dt)

        cases = {c["id"]: c for c in self.cases.list(user_id, as_of=now_str)}
        open_actions = self.actions.list(
            user_id, states=["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER"], as_of=now_str
        )
        closed_actions = self.actions.list(user_id, states=["CLOSED"], as_of=now_str)
        active_alerts = self.alerts.list(user_id, status="ACTIVE", as_of=now_str)

        urgent_risks: list[dict[str, Any]] = []
        expected_from_me: list[dict[str, Any]] = []
        waiting_on_others: list[dict[str, Any]] = []
        completed_today: list[dict[str, Any]] = []
        tomorrow_priorities: list[dict[str, Any]] = []

        # 1) Acil & Riskli Konular
        seen_alert_cases: set[str] = set()
        for al in active_alerts:
            if al["severity"] in {"CRITICAL", "HIGH"} or al["is_red_line"]:
                urgent_risks.append(
                    {
                        "alert_id": al["id"],
                        "case_id": al["case_id"],
                        "action_item_id": al["action_item_id"],
                        "title": al["title"],
                        "reason": al["reason"],
                        "severity": al["severity"],
                        "alert_kind": al["alert_kind"],
                        "source_message_id": al["source_message_id"],
                        "source_quote": al["source_quote"],
                    }
                )
                seen_alert_cases.add(al["case_id"])

        # 2) Benden Beklenenler vs Başkalarından Beklenenler vs Yarın Öncelikleri
        for act in open_actions:
            c = cases.get(act["case_id"])
            if not c or c["status"] == "CLOSED":
                continue
            dl_dt = parse_iso(act["deadline_at"])
            entry = {
                "action_id": act["id"],
                "case_id": act["case_id"],
                "case_title": c["title"],
                "account_display": c["account_display"],
                "description": act["description"],
                "action_type": act["action_type"],
                "ball_in_court": act["ball_in_court"],
                "waiting_on": act["waiting_on"],
                "urgency": act["urgency"],
                "is_red_line": act["is_red_line"],
                "state": act["state"],
                "checkpoint_stage": act["checkpoint_stage"],
                "deadline_at": act["deadline_at"],
                "source_message_id": act["source_message_id"],
                "source_quote": act["source_quote"],
            }
            if act["ball_in_court"] == "ME":
                expected_from_me.append(entry)
                if (act["is_red_line"] or act["urgency"] == "CRITICAL") and act["case_id"] not in seen_alert_cases:
                    urgent_risks.append(
                        {
                            "alert_id": None,
                            "case_id": act["case_id"],
                            "action_item_id": act["id"],
                            "title": f"Acil Aksiyon: {c['title']}",
                            "reason": ", ".join(c["priority_reasons"]) or act["description"][:120],
                            "severity": "CRITICAL",
                            "alert_kind": "URGENT_ACTION",
                            "source_message_id": act["source_message_id"],
                            "source_quote": act["source_quote"],
                        }
                    )
            else:
                entry["silence_label"] = (
                    "Görüldü / İşlemde" if act["state"] == "ACKNOWLEDGED_IN_PROGRESS"
                    else ("Halloldu mu? (Onay Bekliyor)" if act["state"] == "ASK_USER" else "Cevap Yok (Sessizlik)")
                )
                waiting_on_others.append(entry)

            if dl_dt <= tomorrow_dt or act["checkpoint_stage"] >= 2 or act["is_red_line"]:
                tomorrow_priorities.append(entry)

        # 3) Gün içinde kapananlar
        for act in closed_actions:
            c = cases.get(act["case_id"])
            closed_ts = act.get("closed_at") or ""
            closed_today = bool(closed_ts) and parse_iso(closed_ts).astimezone(local_tz).date() == today
            if closed_today or not closed_ts:
                completed_today.append(
                    {
                        "action_id": act["id"],
                        "case_id": act["case_id"],
                        "case_title": c["title"] if c else act["description"][:80],
                        "description": act["description"],
                        "closed_reason": act.get("closed_reason") or "Tamamlandı",
                        "closed_at": closed_ts,
                        "source_message_id": act["source_message_id"],
                        "source_quote": act["source_quote"],
                    }
                )

        aging_forgotten = self.sla.list_aging_forgotten(user_id, as_of=now_dt)

        period_tr = {"MORNING": "Sabah", "NOON": "Öğle", "EVENING": "Akşam"}.get(period, period)
        headline = (
            f"{period_tr} Brifingi ({now_str[:16].replace('T', ' ')}): "
            f"{len(urgent_risks)} acil risk, {len(expected_from_me)} sizden beklenen aksiyon, "
            f"{len(waiting_on_others)} dış/iç takipte iş, {len(completed_today)} tamamlanan."
        )

        content = {
            "period": period,
            "period_label": period_tr,
            "as_of": now_str,
            "headline": headline,
            "urgent_risks": urgent_risks,
            "expected_from_me": expected_from_me,
            "waiting_on_others": waiting_on_others,
            "completed_today": completed_today,
            "tomorrow_priorities": tomorrow_priorities[:10],
            "aging_forgotten": aging_forgotten[:10],
        }

        if save:
            return self.briefings.save(user_id=user_id, period=period, as_of=now_str, content=content)
        return {"id": None, "user_id": user_id, "period": period, "as_of": now_str, "content": content}
