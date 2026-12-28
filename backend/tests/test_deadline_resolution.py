from __future__ import annotations

import pytest

from src.ai.heuristic_analyzer import resolve_explicit_deadline
from src.domain.analysis_models import ExplicitDeadlineComponents


def test_resolve_explicit_deadline_uses_user_timezone_and_converts_to_utc():
    deadline = ExplicitDeadlineComponents(
        year=2027,
        month=1,
        day=1,
        hour=14,
        minute=0,
        source_phrase="Cuma 14:00",
    )

    resolved = resolve_explicit_deadline(
        deadline,
        sent_at="2026-12-26T09:00:00+00:00",
        timezone_name="Europe/Istanbul",
        source_text="Toplantı Cuma 14:00'e kadar yapılacak.",
    )

    assert resolved.isoformat() == "2027-01-01T11:00:00+00:00"


@pytest.mark.parametrize(
    "deadline",
    [
        ExplicitDeadlineComponents(
            year=2027,
            month=2,
            day=30,
            hour=14,
            minute=0,
            source_phrase="30 Şubat 14:00",
        ),
        ExplicitDeadlineComponents(
            year=2027,
            month=1,
            day=2,
            hour=14,
            minute=0,
            source_phrase="Cuma 14:00",
        ),
    ],
)
def test_resolve_explicit_deadline_rejects_invalid_date_or_weekday(deadline):
    with pytest.raises(ValueError):
        resolve_explicit_deadline(
            deadline,
            sent_at="2026-12-26T09:00:00+00:00",
            timezone_name="Europe/Istanbul",
            source_text="30 Şubat 14:00 veya Cuma 14:00",
        )


def test_resolve_explicit_deadline_rejects_deadline_before_email_time():
    deadline = ExplicitDeadlineComponents(
        year=2026,
        month=12,
        day=25,
        hour=14,
        minute=0,
        source_phrase="25 Aralık 14:00",
    )

    with pytest.raises(ValueError):
        resolve_explicit_deadline(
            deadline,
            sent_at="2026-12-26T09:00:00+00:00",
            timezone_name="Europe/Istanbul",
            source_text="25 Aralık 14:00",
        )
