"""Cases added after the AI self-review (specs/001-sla-tracking/ai-self-review.md)."""

import random
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_dashboard import CREATED, add_ticket, clock, mixed  # noqa: F401
from test_tickets import assert_problem

from ticket_api import security, sla
from ticket_api.models import User


def minute_by_minute(priority: str, created: datetime) -> datetime:
    """Independent and slow: counts every weekday minute."""
    left, current = sla.SLA_HOURS[priority] * 60, created
    while left:
        left -= current.weekday() < 5
        current += timedelta(minutes=1)
    return current


def test_due_dates_match_an_independent_count():
    rng = random.Random(13)
    for _ in range(60):
        created = datetime(2026, 12, 1, tzinfo=UTC) + timedelta(minutes=rng.randrange(60 * 24 * 60))
        for priority in sla.SLA_HOURS:
            assert sla.due_at(priority, created) == minute_by_minute(priority, created), created


@pytest.mark.parametrize(
    ("created", "due"),
    [
        (datetime(2026, 12, 31, 12, tzinfo=UTC), datetime(2027, 1, 1, 12, tzinfo=UTC)),
        (datetime(2028, 2, 28, 12, tzinfo=UTC), datetime(2028, 2, 29, 12, tzinfo=UTC)),
        (datetime(2026, 12, 25, 12, tzinfo=UTC), datetime(2026, 12, 28, 12, tzinfo=UTC)),
    ],
    ids=["year end", "leap day", "holiday has no special handling"],
)
def test_calendar_boundaries(created, due):
    assert sla.due_at("high", created) == due


@pytest.mark.parametrize("caller", ["owner", "other", "agent"])
def test_dashboard_agrees_with_the_ticket_list(anonymous, people, clock, mixed, caller):  # noqa: F811
    headers = people[caller]["headers"]
    for seconds in (0, 1):
        clock[0] = CREATED + timedelta(seconds=seconds)
        items = anonymous.get("/tickets?limit=100", headers=headers).json()["items"]
        board = anonymous.get("/dashboard", headers=headers).json()
        assert board["total"] == len(items)
        assert board["overdue"] == sum(t["is_overdue"] for t in items)
        for status in sla.STATUSES:
            assert board[status] == sum(t["status"] == status for t in items)


@pytest.mark.parametrize("role", ["admin", "", "Agent"])
def test_unknown_role_gets_no_data_from_list_or_dashboard(anonymous, db, people, mixed, role):  # noqa: F811
    db.execute(text("PRAGMA ignore_check_constraints=ON"))
    db.get(User, people["owner"]["id"]).role = role
    db.commit()
    headers = people["owner"]["headers"]
    assert anonymous.get("/tickets", headers=headers).json()["total"] == 0
    board = anonymous.get("/dashboard", headers=headers).json()
    assert (board["total"], board["overdue"]) == (0, 0)


def test_dashboard_rejects_an_expired_token(anonymous, people):
    past = datetime.now(UTC) - timedelta(hours=1)
    claims = {"sub": "1", "iss": "ticket-api", "iat": past, "exp": past}
    token = jwt.encode(claims, security.jwt_secret(), algorithm="HS256")
    response = anonymous.get("/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert_problem(response, 401)


def test_agent_priority_change_moves_the_due_date(anonymous, people, clock, add_ticket):  # noqa: F811
    ticket = add_ticket(priority="low")
    body = anonymous.patch(
        f"/tickets/{ticket.id}", json={"priority": "medium"}, headers=people["agent"]["headers"]
    ).json()
    assert body["due_at"] == "2026-12-14T10:00:00Z"


def test_database_rejects_an_unknown_priority(db, people):
    with pytest.raises(IntegrityError):
        db.execute(
            text(
                "INSERT INTO tickets (title, description, status, priority, requester_id,"
                " created_at, updated_at) VALUES ('t', 'd', 'open', 'urgent', 1,"
                " '2026-12-01', '2026-12-01')"
            )
        )
