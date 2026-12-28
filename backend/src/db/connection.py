"""Birleşik SQLite (yerel/test) + PostgreSQL (Docker/Azure) veritabanı bağlantı motoru.

Tablo DDL tanımları `src/db/models/` altında tutulur.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from src.core.config import settings
from src.db.models import ALL_SCHEMA_STATEMENTS


def _is_postgres(url: str) -> bool:
    return url.startswith("postgresql://") or url.startswith("postgres://")


class DBConnection:
    """SQLite ve PostgreSQL için tek tip parametreli SQL yürütücü."""

    def __init__(self, database_url: str | None = None) -> None:
        self.url = database_url or settings.DATABASE_URL
        self.is_pg = _is_postgres(self.url)
        self._lock = threading.RLock()
        self._memory_conn: sqlite3.Connection | None = None
        if not self.is_pg and self.url.startswith("sqlite:///"):
            raw_path = self.url.replace("sqlite:///", "", 1)
            if raw_path != ":memory:":
                Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _raw_connect(self):
        if self.is_pg:
            import psycopg  # type: ignore
            from psycopg.rows import dict_row  # type: ignore

            return psycopg.connect(self.url, row_factory=dict_row)
        raw_path = self.url.replace("sqlite:///", "", 1)
        if raw_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._memory_conn.row_factory = sqlite3.Row
                self._memory_conn.execute("PRAGMA foreign_keys = ON")
            return self._memory_conn
        conn = sqlite3.connect(raw_path, check_same_thread=False, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _adapt_sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.is_pg else sql

    @contextmanager
    def session(self) -> Iterator[Any]:
        with self._lock:
            conn = self._raw_connect()
            keep_open = (not self.is_pg) and (conn is self._memory_conn)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                if not keep_open:
                    conn.close()

    def execute(self, sql: str, params: tuple | list = ()) -> None:
        with self.session() as conn:
            cur = conn.cursor()
            cur.execute(self._adapt_sql(sql), tuple(params))

    def fetchone(self, sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
        with self.session() as conn:
            cur = conn.cursor()
            cur.execute(self._adapt_sql(sql), tuple(params))
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def fetchall(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        with self.session() as conn:
            cur = conn.cursor()
            cur.execute(self._adapt_sql(sql), tuple(params))
            return [dict(r) for r in cur.fetchall()]

    def init_schema(self) -> None:
        with self.session() as conn:
            cur = conn.cursor()
            for stmt in ALL_SCHEMA_STATEMENTS:
                cur.execute(stmt)


_DEFAULT_DB: DBConnection | None = None


def get_db() -> DBConnection:
    global _DEFAULT_DB
    if _DEFAULT_DB is None:
        settings.ensure_dirs()
        _DEFAULT_DB = DBConnection()
    return _DEFAULT_DB


def set_db(db: DBConnection) -> None:
    global _DEFAULT_DB
    _DEFAULT_DB = db


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)
