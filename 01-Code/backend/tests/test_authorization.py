"""Authorization matrix: every protected endpoint for each kind of caller."""

import pytest
from sqlalchemy import text
from test_tickets import assert_problem

from ticket_api import security
from ticket_api.main import app
from ticket_api.models import Comment, Ticket, TriageLog, User

# endpoint: (method, path, body, success status)
TICKET_ENDPOINTS = {
    "read ticket": ("GET", "/tickets/{id}", None, 200),
    "edit ticket": ("PATCH", "/tickets/{id}", {"priority": "high"}, 200),
    "change status": ("PATCH", "/tickets/{id}/status", {"status": "in_progress"}, 200),
    "read comments": ("GET", "/tickets/{id}/comments", None, 200),
    "add comment": ("POST", "/tickets/{id}/comments", {"body": "Hello"}, 201),
}
# Only agents triage. Employees, including the ticket owner, are refused.
AGENT_TICKET_ENDPOINTS = {
    "AI triage": ("POST", "/tickets/{id}/triage", None, 200),
    "triage decision": (
        "POST",
        "/tickets/{id}/triage/decision",
        {"category": "hardware", "priority": "high", "reply": "We are on it."},
        200,
    ),
}
CHAT = {"messages": [{"role": "user", "content": "How do I reset my password?"}]}
OTHER_ENDPOINTS = {
    "list tickets": ("GET", "/tickets", None, {"owner": 200, "other": 200, "agent": 200}),
    "create ticket": (
        "POST",
        "/tickets",
        {"title": "Mouse", "description": "Broken"},
        {"owner": 201, "other": 201, "agent": 201},
    ),
    "own profile": ("GET", "/users/me", None, {"owner": 200, "other": 200, "agent": 200}),
    "dashboard": ("GET", "/dashboard", None, {"owner": 200, "other": 200, "agent": 200}),
    "list users": ("GET", "/users", None, {"owner": 403, "other": 403, "agent": 200}),
    "triage log": ("GET", "/triage-log", None, {"owner": 403, "other": 403, "agent": 200}),
    "chat": ("POST", "/chat", CHAT, {"owner": 200, "other": 200, "agent": 200}),
}
# Day 15 Ticket Assistant. Without a model client /agent/ask answers 503 after the sign-in check;
# unknown approval and trace ids are 404 for everyone signed in (ownership: test_agent_api.py).
NO_ID = "0" * 32
AGENT_ASSISTANT_ENDPOINTS = {
    "agent ask": ("POST", "/agent/ask", {"message": "Status of my laptop ticket?"}, 503),
    "agent decision": (
        "POST",
        "/agent/actions/{action_id}/decision",
        {"decision": "approve"},
        404,
    ),
    "agent trace": ("GET", "/agent/traces/{trace_id}", None, 404),
}
PUBLIC = {("/health", "get"), ("/users", "post"), ("/token", "post")}


@pytest.fixture
def ticket(db, people) -> Ticket:
    item = Ticket(title="Laptop", description="Broken", requester_id=people["owner"]["id"])
    db.add(item)
    db.commit()
    return item


def call(client, people, caller, endpoint, ticket_id=0):
    method, path, body, _ = endpoint
    headers = people[caller]["headers"] if caller in people else {}
    return client.request(method, path.format(id=ticket_id), json=body, headers=headers)


@pytest.mark.parametrize("name", TICKET_ENDPOINTS)
@pytest.mark.parametrize(
    ("caller", "expected"),
    [("owner", "success"), ("agent", "success"), ("other", 403), ("anonymous", 401)],
)
def test_ticket_endpoints(anonymous, db, people, ticket, name, caller, expected):
    endpoint = TICKET_ENDPOINTS[name]
    response = call(anonymous, people, caller, endpoint, ticket.id)
    if expected == "success":
        assert response.status_code == endpoint[3], response.text
        return
    assert_problem(response, expected)
    assert "Laptop" not in response.text
    db.refresh(ticket)
    assert (ticket.status, ticket.priority) == ("open", "medium")
    assert db.query(Comment).count() == 0


@pytest.mark.parametrize("name", AGENT_TICKET_ENDPOINTS)
@pytest.mark.parametrize(
    ("caller", "expected"),
    [("agent", "success"), ("owner", 403), ("other", 403), ("anonymous", 401)],
)
def test_agent_ticket_endpoints(anonymous, db, people, ticket, provider, name, caller, expected):
    endpoint = AGENT_TICKET_ENDPOINTS[name]
    response = call(anonymous, people, caller, endpoint, ticket.id)
    if expected == "success":
        assert response.status_code == endpoint[3], response.text
        return
    assert_problem(response, expected)
    assert "Laptop" not in response.text
    assert provider.calls == []  # refused before any text could reach the provider
    db.refresh(ticket)
    assert (ticket.priority, ticket.category) == ("medium", "other")
    assert db.query(Comment).count() == 0
    assert db.query(TriageLog).count() == 0


@pytest.mark.parametrize("name", OTHER_ENDPOINTS)
@pytest.mark.parametrize("caller", ["owner", "other", "agent", "anonymous"])
def test_other_endpoints(anonymous, people, name, caller):
    endpoint = OTHER_ENDPOINTS[name]
    response = call(anonymous, people, caller, endpoint)
    assert response.status_code == endpoint[3].get(caller, 401), response.text


@pytest.mark.parametrize("name", AGENT_ASSISTANT_ENDPOINTS)
@pytest.mark.parametrize("caller", ["owner", "other", "agent", "anonymous"])
def test_agent_assistant_endpoints(anonymous, db, people, name, caller):
    method, path, body, expected = AGENT_ASSISTANT_ENDPOINTS[name]
    headers = people[caller]["headers"] if caller in people else {}
    url = path.format(action_id=NO_ID, trace_id=NO_ID)
    response = anonymous.request(method, url, json=body, headers=headers)
    assert_problem(response, expected if caller in people else 401)
    assert db.query(Comment).count() == 0


def test_matrix_covers_every_endpoint():
    tested = {
        (path.replace("{id}", "{ticket_id}"), method.lower())
        for method, path, *_ in [
            *TICKET_ENDPOINTS.values(),
            *AGENT_TICKET_ENDPOINTS.values(),
            *OTHER_ENDPOINTS.values(),
            *AGENT_ASSISTANT_ENDPOINTS.values(),
        ]
    }
    actual = {(path, method) for path, item in app.openapi()["paths"].items() for method in item}
    assert tested | PUBLIC == actual


def test_employee_list_has_only_own_tickets_even_with_filters(anonymous, people, ticket):
    def ids(caller: str, query: str = "") -> list[int]:
        page = anonymous.get(f"/tickets{query}", headers=people[caller]["headers"]).json()
        assert page["total"] == len(page["items"])
        return [t["id"] for t in page["items"]]

    assert ids("owner") == [ticket.id]
    assert ids("agent") == [ticket.id]
    assert ids("other") == []
    assert ids("other", "?status=open&priority=medium") == []


def test_new_tickets_and_comments_belong_to_the_signed_in_user(anonymous, people, ticket):
    headers = people["agent"]["headers"]
    created = anonymous.post(
        "/tickets", json={"title": "Mouse", "description": "Broken"}, headers=headers
    ).json()
    assert created["requester_name"] == "Chen"
    comment = anonymous.post(
        f"/tickets/{ticket.id}/comments", json={"body": "Hi"}, headers=headers
    ).json()
    assert (comment["author_id"], comment["author_name"]) == (people["agent"]["id"], "Chen")


def test_role_is_read_from_the_database_for_each_request(anonymous, db, people, ticket):
    headers = people["agent"]["headers"]
    assert anonymous.get(f"/tickets/{ticket.id}", headers=headers).status_code == 200
    db.get(User, people["agent"]["id"]).role = "employee"
    db.commit()
    assert_problem(anonymous.get(f"/tickets/{ticket.id}", headers=headers), 403)
    assert_problem(anonymous.get("/users", headers=headers), 403)


@pytest.mark.parametrize("role", ["admin", "", "Agent"])
def test_unknown_role_has_no_access(anonymous, db, people, ticket, role):
    assert not security.can_access(User(id=ticket.requester_id, role=role), ticket)
    db.execute(text("PRAGMA ignore_check_constraints=ON"))
    db.get(User, people["owner"]["id"]).role = role
    db.commit()
    db.execute(text("PRAGMA ignore_check_constraints=OFF"))
    response = anonymous.get(f"/tickets/{ticket.id}", headers=people["owner"]["headers"])
    assert_problem(response, 403)


def test_refusal_comes_before_body_validation(anonymous, people, ticket):
    url = f"/tickets/{ticket.id}"
    assert_problem(anonymous.patch(url, json={"bad": 1}, headers=people["other"]["headers"]), 403)
    assert_problem(anonymous.patch(url, json={"bad": 1}), 401)
