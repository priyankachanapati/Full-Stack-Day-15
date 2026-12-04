from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from ticket_api import sla

# December 2026: Mon 7, Tue 8, Wed 9, Thu 10, Fri 11, Sat 12, Sun 13, Mon 14


def at(day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


@pytest.mark.parametrize(
    ("priority", "created", "due"),
    [
        ("high", at(9, 10), at(10, 10)),  # Wednesday to Thursday
        ("medium", at(7, 10), at(10, 10)),  # Monday to Thursday
        ("low", at(7, 0), at(12, 0)),  # full week: ends with Friday
        ("high", at(11, 12), at(14, 12)),  # Friday afternoon continues on Monday
        ("high", at(11, 0), at(12, 0)),  # ends exactly with Friday
        ("high", at(11, 0, 1), at(14, 0, 1)),  # one minute later is after the weekend
        ("high", at(12, 15), at(15, 0)),  # Saturday: starts Monday 00:00
        ("high", at(13, 23, 59), at(15, 0)),  # Sunday: the same
        ("medium", at(10, 18), at(15, 18)),  # Thursday, over one weekend
        ("low", at(9, 6), at(16, 6)),  # Wednesday to Wednesday
        ("low", at(12, 0), at(19, 0)),  # Saturday: the whole following week
    ],
)
def test_due_date_table(priority, created, due):
    assert sla.due_at(priority, created) == due


def test_policy_covers_exactly_the_ticket_priorities():
    assert sla.SLA_HOURS == {"high": 24, "medium": 72, "low": 120}


def test_other_time_zones_are_converted_before_counting():
    ahead = timezone(timedelta(hours=5, minutes=30))
    # Saturday 02:00 at +05:30 is still Friday 20:30 UTC
    created = datetime(2026, 12, 12, 2, 0, tzinfo=ahead)
    assert sla.due_at("high", created) == at(14, 20, 30)
    assert sla.due_at("high", created).utcoffset() == timedelta(0)


def test_times_without_zone_and_unknown_priorities_are_rejected():
    with pytest.raises(ValueError, match="time zone"):
        sla.due_at("high", datetime(2026, 12, 9))
    with pytest.raises(ValueError, match="time zone"):
        sla.is_overdue("open", "high", at(9), datetime(2026, 12, 9))
    with pytest.raises(ValueError, match="priority"):
        sla.due_at("urgent", at(9))


@pytest.mark.parametrize("status", ["open", "in_progress"])
@pytest.mark.parametrize(
    ("offset", "expected"),
    [(timedelta(seconds=-1), False), (timedelta(0), False), (timedelta(seconds=1), True)],
)
def test_overdue_before_at_and_after_the_deadline(status, offset, expected):
    assert sla.is_overdue(status, "high", at(9, 10), at(10, 10) + offset) is expected


@pytest.mark.parametrize("status", ["resolved", "closed"])
def test_finished_tickets_are_never_overdue(status):
    assert sla.is_overdue(status, "high", at(1), at(31)) is False


def test_priority_change_moves_the_due_date_from_the_same_start():
    created = at(7, 10)
    assert sla.due_at("low", created) == at(14, 10)
    assert sla.due_at("high", created) == at(8, 10)


def test_summary_counts_every_status_and_overdue():
    now = at(10, 12)
    rows = [
        ("open", "high", at(9, 10)),  # overdue
        ("open", "low", at(9, 10)),
        ("in_progress", "high", at(8, 10)),  # overdue
        ("resolved", "high", at(1, 10)),
        ("closed", "high", at(1, 10)),
        ("closed", "low", at(1, 10)),
    ]
    assert sla.summarise(rows, now) == {
        "total": 6,
        "open": 2,
        "in_progress": 1,
        "resolved": 1,
        "closed": 2,
        "overdue": 2,
    }
    assert set(sla.summarise([], now).values()) == {0}


def test_module_has_no_web_or_database_code():
    source = Path(sla.__file__).read_text()
    assert "fastapi" not in source
    assert "sqlalchemy" not in source
