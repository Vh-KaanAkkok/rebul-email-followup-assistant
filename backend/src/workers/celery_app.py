"""Celery Worker + Beat Zamanlanmış İşler (Docker ortamı için).

Zamanlanmış İşler (`Scheduled Jobs`):
1. Her 15 dakikada bir deterministik Üç Aşamalı SLA & Sessizlik kontrolü (`sla_sweep`)
2. Sabah (08:30), Öğle (13:00), Akşam (17:30) periyodik Brifing üretimi
3. Yapılandırılmışsa Microsoft Graph salt okunur posta kutusu taraması
"""
from __future__ import annotations

import asyncio
import logging

from src.core.config import settings
from src.core.logging import configure_logging
from src.db.connection import get_db
from src.repositories.user_repository import UserRepository
from src.services.briefing_service import BriefingService
from src.services.sla_engine import SLAEngine

logger = logging.getLogger(__name__)

try:
    from celery import Celery  # type: ignore
    from celery.schedules import crontab  # type: ignore

    celery_app = Celery(
        "rebul_mail_assistant",
        broker=settings.CELERY_BROKER_URL,
        backend=settings.CELERY_RESULT_BACKEND,
    )
    celery_app.conf.timezone = settings.TIMEZONE
    celery_app.conf.beat_schedule = {
        "sla-silence-sweep-15m": {
            "task": "src.workers.celery_app.run_sla_sweep_all",
            "schedule": 900.0,
        },
        "briefing-morning": {
            "task": "src.workers.celery_app.run_periodic_briefing_all",
            "schedule": crontab(hour=8, minute=30),
            "args": ("MORNING",),
        },
        "briefing-noon": {
            "task": "src.workers.celery_app.run_periodic_briefing_all",
            "schedule": crontab(hour=13, minute=0),
            "args": ("NOON",),
        },
        "briefing-evening": {
            "task": "src.workers.celery_app.run_periodic_briefing_all",
            "schedule": crontab(hour=17, minute=30),
            "args": ("EVENING",),
        },
    }

    @celery_app.task(name="src.workers.celery_app.run_sla_sweep_all")
    def run_sla_sweep_all() -> dict:
        configure_logging(settings.LOG_LEVEL, json_format=(settings.LOG_FORMAT == "json"), redact_pii=settings.LOG_REDACT_PII)
        db = get_db()
        engine = SLAEngine(db)
        users = UserRepository(db)
        out = {}
        for u in users.list_users():
            out[u["id"]] = engine.evaluate_user(u["id"])
        logger.info("SLA taraması tamamlandı: %s", out)
        return out

    @celery_app.task(name="src.workers.celery_app.run_periodic_briefing_all")
    def run_periodic_briefing_all(period: str = "MORNING") -> dict:
        configure_logging(settings.LOG_LEVEL, json_format=(settings.LOG_FORMAT == "json"), redact_pii=settings.LOG_REDACT_PII)
        db = get_db()
        svc = BriefingService(db)
        users = UserRepository(db)
        out = {}
        for u in users.list_users():
            brf = svc.generate_briefing(u["id"], period=period, save=True)
            out[u["id"]] = brf["id"]
        logger.info("Periyodik %s brifingi üretildi: %s", period, out)
        return out

except ImportError:
    # Celery kurulu olmayan yerel ortamda modül import hatası vermez
    celery_app = None
    _ = asyncio
