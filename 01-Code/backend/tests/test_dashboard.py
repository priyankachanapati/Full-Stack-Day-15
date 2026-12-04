from datetime import UTC, datetime, timedelta

import pytest
from test_tickets import assert_problem

from ticket_api.main import app, get_now
from ticket_api.models import Ticket

CREATED = datetime(2026, 12, 9, 10, tzinfo=UTC)  # Wednesday


@pytest.fixture
def clock():
    moment = [CREATED]
    app.dependency_overrides[get_now] = lambda: moment[0]
    yield moment
    app.dependency_overrides.pop(get_now, None)


@pytest.fixture
def add_ticket(db, people):
    def add(owner="owner", created=CREATED, priority="high", status="open") -> Ticket:
        ticket = Ticket(
            title="Secret title",
            description="Text",
            status=status,
            priority=priority,
            requester_id=people[owner]["id"],
            created_at=created,
            updated_at=created,
        )
        db.add(ticket)
        db.commit()
        return ticket

    return add


def test_new_ticket_has_due_date_from_its_creation_time(client, clock, make_ticket):
    ticket = make_ticket(priority="high")
    assert ticket["created_at"] == "2026-12-09T10:00:00Z"
    assert (ticket["due_at"], ticket["is_overdue"]) == ("2026-12-10T10:00:00Z", False)


def test_due_date_skips_the_weekend(client, clock, add_ticket):
    ticket = add_ticket(created=datetime(2026, 12, 11, 12, tzinfo=UTC))
    assert client.get(f"/tickets/{ticket.id}").json()["due_at"] == "2026-12-14T12:00:00Z"


def test_overdue_follows_the_time_without_any_write(client, db, clock, add_ticket):
    ticket = add_ticket()
    url = f"/tickets/{ticket.id}"
    clock[0] = CREATED + timedelta(hours=24)
    assert client.get(url).json()["is_overdue"] is False
    clock[0] += timedelta(seconds=1)
    assert client.get(url).json()["is_overdue"] is True
    assert client.get("/tickets").json()["items"][0]["is_overdue"] is True
    db.refresh(ticket)
    assert ticket.updated_at == CREATED


def test_priority_change_recalculates_from_creation(client, clock, add_ticket):
    ticket = add_ticket(priority="low")
    clock[0] = CREATED + timedelta(hours=30)
    body = client.patch(f"/tickets/{ticket.id}", json={"priority": "high"}).json()
    assert (body["due_at"], body["is_overdue"]) == ("2026-12-10T10:00:00Z", True)
    body = client.patch(f"/tickets/{ticket.id}", json={"priority": "low"}).json()
    assert (body["due_at"], body["is_overdue"]) == ("2026-12-16T10:00:00Z", False)


def test_resolve_stops_and_reopen_restores_overdue(client, clock, add_ticket):
    ticket = add_ticket(status="in_progress")
    clock[0] = CREATED + timedelta(days=5)
    url = f"/tickets/{ticket.id}/status"
    results = [client.patch(url, json={"status": s}).json() for s in ("resolved", "in_progress")]
    assert [r["is_overdue"] for r in results] == [False, True]
    assert {r["due_at"] for r in results} == {"2026-12-10T10:00:00Z"}


@pytest.mark.parametrize(
    "field", [{"due_at": "2030-01-01T00:00:00Z"}, {"is_overdue": False}, {"sla_hours": 1}]
)
def test_clients_cannot_set_sla_fields(client, clock, add_ticket, field):
    body = {"title": "Laptop", "description": "Broken"}
    assert_problem(client.post("/tickets", json=body | field), 422)
    assert_problem(client.patch(f"/tickets/{add_ticket().id}", json=field), 422)


def test_missing_ticket_is_still_404(client, clock):
    assert_problem(client.get("/tickets/99"), 404)


@pytest.fixture
def mixed(add_ticket):
    old = CREATED - timedelta(days=7)
    add_ticket(created=old)  # overdue
    add_ticket(status="in_progress", created=old, priority="low")  # due exactly at CREATED
    add_ticket(status="resolved", created=old)
    add_ticket(status="closed", created=old)
    add_ticket(priority="low")
    add_ticket(owner="other", created=old)  # overdue, other employee


def test_dashboard_counts_by_role(anonymous, people, clock, mixed):
    def counts(caller: str) -> tuple:
        body = anonymous.get("/dashboard", headers=people[caller]["headers"]).json()
        assert body["sla_hours"] == {"high": 24, "medium": 72, "low": 120}
        names = ("total", "open", "in_progress", "resolved", "closed", "overdue")
        return tuple(body[name] for name in names)

    assert counts("owner") == (5, 2, 1, 1, 1, 1)
    assert counts("other") == (1, 1, 0, 0, 0, 1)
    assert counts("agent") == (6, 3, 1, 1, 1, 2)
    clock[0] += timedelta(seconds=1)  # the in-progress ticket passes its deadline
    assert counts("owner") == (5, 2, 1, 1, 1, 2)


def test_dashboard_contains_no_details(client, clock, mixed):
    response = client.get("/dashboard")
    assert set(response.json()) == {
        "total", "open", "in_progress", "resolved", "closed", "overdue", "sla_hours"
    }  # fmt: skip
    assert "Secret" not in response.text


def test_dashboard_without_tickets_is_zero(client, clock):
    body = client.get("/dashboard").json()
    assert body.pop("sla_hours")
    assert set(body.values()) == {0}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nope"}])
def test_dashboard_requires_a_valid_token(anonymous, headers):
    assert_problem(anonymous.get("/dashboard", headers=headers), 401)


def test_real_clock_is_used_outside_tests():
    assert abs(get_now() - datetime.now(UTC)) < timedelta(seconds=5)
