from itertools import product

import pytest

PATHS = {
    "open": [],
    "in_progress": ["in_progress"],
    "resolved": ["in_progress", "resolved"],
    "closed": ["closed"],
}
ALLOWED = {
    ("open", "in_progress"),
    ("open", "closed"),
    ("in_progress", "open"),
    ("in_progress", "resolved"),
    ("resolved", "in_progress"),
    ("resolved", "closed"),
}


def assert_problem(response, status: int) -> dict:
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert {"type", "title", "status", "detail"} <= set(body)
    assert body["status"] == status
    assert "Traceback" not in response.text
    return body


def test_create_returns_201_location_and_defaults(client, make_ticket, user_id):
    ticket = make_ticket()
    assert (ticket["status"], ticket["priority"]) == ("open", "medium")
    assert ticket["allowed_transitions"] == ["in_progress", "closed"]
    assert ticket["created_at"].endswith("Z")
    response = client.post("/tickets", json={"title": "Mouse", "description": "Broken"})
    assert response.headers["location"] == f"/tickets/{response.json()['id']}"
    assert client.get(response.headers["location"]).json() == response.json()


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"title": "ab"}, "title"),
        ({"title": "   "}, "title"),
        ({"title": "x" * 101}, "title"),
        ({"description": " "}, "description"),
        ({"priority": "urgent"}, "priority"),
        ({"status": "closed"}, "status"),
    ],
)
def test_create_rejects_invalid_fields(client, user_id, changes, field):
    body = {"title": "Laptop", "description": "Broken"}
    problem = assert_problem(client.post("/tickets", json=body | changes), 422)
    assert field in [e["field"] for e in problem["errors"]]


def test_the_client_cannot_choose_the_requester(client, people):
    body = {"title": "Laptop", "description": "Broken", "requester_id": people["other"]["id"]}
    assert_problem(client.post("/tickets", json=body), 422)


def test_missing_ticket_is_404_everywhere(client, user_id):
    assert_problem(client.get("/tickets/99"), 404)
    assert_problem(client.patch("/tickets/99", json={"title": "New title"}), 404)
    assert_problem(client.patch("/tickets/99/status", json={"status": "closed"}), 404)
    assert_problem(client.get("/tickets/99/comments"), 404)
    comment = {"body": "Hi"}
    assert_problem(client.post("/tickets/99/comments", json=comment), 404)


def test_filters_and_pagination(client, make_ticket):
    first = make_ticket(priority="high")
    second = make_ticket(priority="low")
    third = make_ticket(priority="high")
    client.patch(f"/tickets/{third['id']}/status", json={"status": "closed"})

    def ids(query: str) -> list[int]:
        return [t["id"] for t in client.get(f"/tickets{query}").json()["items"]]

    assert ids("") == [third["id"], second["id"], first["id"]]
    assert ids("?priority=high") == [third["id"], first["id"]]
    assert ids("?status=open") == [second["id"], first["id"]]
    assert ids("?status=open&priority=high") == [first["id"]]
    assert ids("?status=resolved") == []
    page = client.get("/tickets?limit=1&offset=1").json()
    assert (page["total"], page["limit"], page["offset"]) == (3, 1, 1)
    assert [t["id"] for t in page["items"]] == [second["id"]]


@pytest.mark.parametrize(
    "query", ["status=bad", "priority=bad", "limit=0", "limit=101", "offset=-1"]
)
def test_list_rejects_bad_query(client, query):
    assert_problem(client.get(f"/tickets?{query}"), 422)


def test_sql_in_filter_is_rejected_and_in_text_is_stored_as_text(client, make_ticket):
    assert_problem(client.get("/tickets", params={"status": "open' OR '1'='1"}), 422)
    text = "'; DROP TABLE tickets; --"
    assert make_ticket(title=text)["title"] == text
    assert client.get("/tickets").json()["total"] == 1


def test_update_changes_only_sent_fields(client, make_ticket):
    ticket = make_ticket()
    updated = client.patch(f"/tickets/{ticket['id']}", json={"priority": "high"}).json()
    assert updated["priority"] == "high"
    assert updated["title"] == ticket["title"]
    assert updated["updated_at"] >= ticket["updated_at"]


@pytest.mark.parametrize("body", [{}, {"title": None}, {"status": "closed"}, {"unknown": 1}])
def test_update_rejects_invalid_bodies(client, make_ticket, body):
    assert_problem(client.patch(f"/tickets/{make_ticket()['id']}", json=body), 422)


@pytest.mark.parametrize(("start", "target"), list(product(PATHS, PATHS)))
def test_all_16_status_changes(client, make_ticket, start, target):
    ticket = make_ticket()
    url = f"/tickets/{ticket['id']}/status"
    for step in PATHS[start]:
        assert client.patch(url, json={"status": step}).status_code == 200
    response = client.patch(url, json={"status": target})
    if (start, target) in ALLOWED:
        assert response.status_code == 200
        assert response.json()["status"] == target
    else:
        assert_problem(response, 409)
    stored = client.get(f"/tickets/{ticket['id']}").json()["status"]
    assert stored == (target if (start, target) in ALLOWED else start)
