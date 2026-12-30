from __future__ import annotations

from datetime import UTC, datetime


def normalize_datetime(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def parse_iso(ts: str) -> datetime:
    cleaned = ts.strip().replace("Z", "+00:00")
    return normalize_datetime(datetime.fromisoformat(cleaned))


def resolve_as_of(as_of: str | datetime | None) -> datetime:
    if isinstance(as_of, str) and as_of.strip():
        return parse_iso(as_of)
    if isinstance(as_of, datetime):
        return normalize_datetime(as_of)
    return datetime.now(UTC)


def normalize_iso_timestamp(ts: str) -> str:
    return parse_iso(ts).isoformat()
