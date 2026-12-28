"""Deterministik Üç Aşamalı SLA, Sessizlik ve Uyku (Dormant) Motoru (ADR-0002).

- İş günleri ve çalışma saatlerine saygılıdır (hafta sonu boş yere alarm üretmez).
- Başlangıçtan deadline'a kadar olan süreyi 3 eşit parçaya böler (stage 1 -> 2 -> 3).
- Yeni e-posta gelmese bile zaman ilerledikçe (sessizlik tetikleyicisi) uyarı üretir.
- `ACKNOWLEDGED_IN_PROGRESS` ("aldık bakıyoruz") aksiyonlarını erken kapatmaz, takibe devam eder.
- Tüm aksiyonları kapanmış ve 21 gün hareketsiz kalmış Vakaları `DORMANT` durumuna alır (UC-18).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from src.core.config import settings
from src.db.connection import DBConnection
from src.repositories.action_repository import ActionRepository
from src.repositories.alert_repository import AlertRepository
from src.repositories.case_repository import CaseRepository
from src.repositories.user_repository import UserRepository


def parse_iso(ts: str) -> datetime:
    cleaned = ts.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def add_working_hours(
    start: datetime,
    hours: int,
    *,
    work_start: int = 9,
    work_end: int = 18,
    work_days: list[int] | None = None,
) -> datetime:
    """İş günü ve mesai saatlerini gözeterek hedef teslim tarihini hesaplar."""
    allowed_days = set(work_days if work_days is not None else [0, 1, 2, 3, 4])
    if not allowed_days:
        allowed_days = {0, 1, 2, 3, 4}
    daily_span = max(1, work_end - work_start)
    remaining = float(max(1, hours))
    cur = start

    # Hafta sonundaysak bir sonraki iş günü başlangıcına taşı
    guard = 0
    while cur.weekday() not in allowed_days and guard < 14:
        cur = (cur + timedelta(days=1)).replace(hour=work_start, minute=0, second=0, microsecond=0)
        guard += 1

    if cur.hour < work_start:
        cur = cur.replace(hour=work_start, minute=0, second=0, microsecond=0)
    elif cur.hour >= work_end:
        cur = (cur + timedelta(days=1)).replace(hour=work_start, minute=0, second=0, microsecond=0)
        while cur.weekday() not in allowed_days:
            cur = (cur + timedelta(days=1)).replace(hour=work_start, minute=0, second=0, microsecond=0)

    while remaining > 0 and guard < 400:
        guard += 1
        end_of_day = cur.replace(hour=work_end, minute=0, second=0, microsecond=0)
        avail = max(0.0, (end_of_day - cur).total_seconds() / 3600.0)
        if remaining <= avail:
            cur = cur + timedelta(hours=remaining)
            break
        remaining -= avail
        cur = (cur + timedelta(days=1)).replace(hour=work_start, minute=0, second=0, microsecond=0)
        while cur.weekday() not in allowed_days:
            cur = (cur + timedelta(days=1)).replace(hour=work_start, minute=0, second=0, microsecond=0)

    return cur.replace(microsecond=0)


def compute_stage_thresholds(start_dt: datetime, deadline_dt: datetime) -> tuple[datetime, datetime, datetime]:
    """Başlangıç -> deadline aralığını 3 eşit dilime böler."""
    total = max((deadline_dt - start_dt).total_seconds(), 3600.0)
    t1 = start_dt + timedelta(seconds=total / 3.0)
    t2 = start_dt + timedelta(seconds=(2.0 * total) / 3.0)
    t3 = deadline_dt
    return t1.replace(microsecond=0), t2.replace(microsecond=0), t3.replace(microsecond=0)


def compute_next_checkpoint(start_dt: datetime, deadline_dt: datetime, *, stage: int) -> datetime:
    t1, t2, t3 = compute_stage_thresholds(start_dt, deadline_dt)
    if stage <= 0:
        return t1
    if stage == 1:
        return t2
    return t3


class SLAEngine:
    def __init__(self, db: DBConnection) -> None:
        self.users = UserRepository(db)
        self.actions = ActionRepository(db)
        self.cases = CaseRepository(db)
        self.alerts = AlertRepository(db)

    def evaluate_user(self, user_id: str, *, as_of: str | datetime | None = None) -> dict[str, Any]:
        """Belirtilen an (`as_of`) için 3 aşamalı SLA, sessizlik ve uyku (DORMANT) kurallarını yürütür."""
        now_dt = parse_iso(as_of) if isinstance(as_of, str) else (as_of or datetime.now(timezone.utc))
        now_str = now_dt.replace(microsecond=0).isoformat()
        profile = self.users.get_profile(user_id)
        allowed_days = set(profile.get("work_days", [0, 1, 2, 3, 4]))

        # Hafta sonu / mesai dışı sessiz koruma (kırmızı çizgi aşımı hariç)
        is_workday = now_dt.weekday() in allowed_days

        open_actions = self.actions.list(
            user_id,
            states=["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER"],
            as_of=now_str,
        )

        triggered_alerts: list[dict[str, Any]] = []
        updated_actions = 0

        for act in open_actions:
            start_dt = parse_iso(act["start_at"])
            deadline_dt = parse_iso(act["deadline_at"])
            t1, t2, t3 = compute_stage_thresholds(start_dt, deadline_dt)

            new_stage = act["checkpoint_stage"]
            if now_dt >= t3:
                new_stage = 3
            elif now_dt >= t2:
                new_stage = max(new_stage, 2)
            elif now_dt >= t1:
                new_stage = max(new_stage, 1)

            if new_stage <= act["checkpoint_stage"]:
                continue

            # Hafta sonu rutin aşama 1-2 uyarısını ertele; yalnızca aşama 3 kırmızı çizgide uyar
            if not is_workday and not (new_stage == 3 and act["is_red_line"]):
                continue

            next_chk = compute_next_checkpoint(start_dt, deadline_dt, stage=new_stage)
            new_state = act["state"]
            if new_stage == 3 and act["ball_in_court"] in {"INTERNAL", "EXTERNAL"}:
                # Mail dışı kapanış (telefon/Teams) kontrol sorusu (UC-20 / fikirlerim.md)
                new_state = "ASK_USER"

            self.actions.update(
                user_id,
                act["id"],
                {
                    "checkpoint_stage": new_stage,
                    "state": new_state,
                    "next_check_at": next_chk.isoformat(),
                    "last_notified_at": now_str,
                },
            )
            updated_actions += 1

            case = self.cases.get(user_id, act["case_id"])
            case_title = case["title"] if case else act["description"][:80]

            # Aşama 2 (son 1/3 dilim) ve Aşama 3 (deadline / SLA aşımı) somut Uyarı üretir
            if new_stage >= 2:
                silent_days = max(0.5, round((now_dt - start_dt).total_seconds() / 86400.0, 1))
                status_tag = "Görüldü/İşlemde ama somut sonuç yok" if act["state"] == "ACKNOWLEDGED_IN_PROGRESS" else "Hiç yanıt gelmedi (Sessizlik)"

                if act["ball_in_court"] == "ME":
                    kind = "COMMITMENT_DUE" if act["action_type"] == "COMMITMENT" else "ACTION_DUE"
                    title = f"{'Söz Verilen Tarih Yaklaşıyor' if kind == 'COMMITMENT_DUE' else 'Yanıt Bekleyen Aksiyon'}: {case_title}"
                    reason = f"Aşama {new_stage}/3 — {act['description'][:120]} (Hedef: {act['deadline_at'][:16].replace('T', ' ')})"
                else:
                    kind = "SLA_BREACHED" if new_stage == 3 else "SILENCE_WARNING"
                    title = f"{'SLA Aşımı / Sessizlik' if new_stage == 3 else 'Yaklaşan Termin / Takip Hatırlatması'}: {case_title}"
                    extra_q = " — Mail dönüşü görünmüyor; telefon/Teams ile halloldu mu?" if new_stage == 3 else ""
                    reason = (
                        f"Aşama {new_stage}/3 | Kimden bekleniyor: {act['waiting_on'] or act['ball_in_court']} | "
                        f"{silent_days} gündür {status_tag}{extra_q}"
                    )

                alrt = self.alerts.create(
                    {
                        "user_id": user_id,
                        "case_id": act["case_id"],
                        "action_item_id": act["id"],
                        "source_message_id": act["source_message_id"],
                        "source_quote": act["source_quote"],
                        "alert_kind": kind,
                        "severity": "CRITICAL" if new_stage == 3 or act["is_red_line"] else "HIGH",
                        "title": title[:160],
                        "reason": reason,
                        "is_red_line": new_stage == 3 or act["is_red_line"],
                        "created_at": now_str,
                    }
                )
                triggered_alerts.append(alrt)

        # 21 gün hareketsiz + tüm aksiyonları kapalı Vakaları DORMANT yap (UC-18)
        dormant_count = 0
        idle_limit = timedelta(days=int(settings.DORMANT_IDLE_DAYS))
        for c in self.cases.list(user_id, status="ACTIVE"):
            c_open = self.actions.list(
                user_id, case_id=c["id"], states=["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER"]
            )
            if not c_open:
                last_dt = parse_iso(c["last_activity_at"])
                if (now_dt - last_dt) >= idle_limit:
                    self.cases.update(user_id, c["id"], {"status": "DORMANT"})
                    dormant_count += 1

        return {
            "as_of": now_str,
            "updated_actions": updated_actions,
            "alerts_triggered": len(triggered_alerts),
            "dormant_cases": dormant_count,
        }

    def list_aging_forgotten(self, user_id: str, *, as_of: str | datetime | None = None) -> list[dict[str, Any]]:
        """Öncelik + bekleme yaşı (FIFO) dengesiyle gözden kaçmış eski işleri sıralar (UC-14)."""
        now_dt = parse_iso(as_of) if isinstance(as_of, str) else (as_of or datetime.now(timezone.utc))
        now_str = now_dt.replace(microsecond=0).isoformat()
        min_days = int(settings.AGING_FORGOTTEN_DAYS)

        open_actions = self.actions.list(
            user_id, states=["OPEN", "ACKNOWLEDGED_IN_PROGRESS", "ASK_USER"], as_of=now_str
        )
        items: list[dict[str, Any]] = []
        for act in open_actions:
            age_days = (now_dt - parse_iso(act["start_at"])).total_seconds() / 86400.0
            if age_days < min_days:
                continue
            case = self.cases.get(user_id, act["case_id"])
            priority = case["priority_score"] if case else 50
            # Öncelik + FIFO yaşlanma bileşik skoru
            fifo_score = round(priority + min(age_days * 3.0, 60.0), 1)
            items.append(
                {
                    "action_id": act["id"],
                    "case_id": act["case_id"],
                    "case_title": case["title"] if case else act["description"][:80],
                    "account_display": case["account_display"] if case else "",
                    "description": act["description"],
                    "ball_in_court": act["ball_in_court"],
                    "waiting_on": act["waiting_on"],
                    "state": act["state"],
                    "age_days": round(age_days, 1),
                    "priority_score": priority,
                    "fifo_score": fifo_score,
                    "source_message_id": act["source_message_id"],
                    "source_quote": act["source_quote"],
                }
            )
        items.sort(key=lambda x: (-x["fifo_score"], -x["age_days"]))
        return items
