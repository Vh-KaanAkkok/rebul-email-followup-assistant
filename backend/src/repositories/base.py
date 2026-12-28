"""Tüm repository sınıflarının taban sınıfı ve ortak yardımcılar."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from src.db.connection import DBConnection, get_db


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class BaseRepository:
    def __init__(self, db: DBConnection | None = None) -> None:
        self.db = db or get_db()
