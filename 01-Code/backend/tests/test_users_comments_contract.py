import json

import pytest
from alembic import command
from alembic.config import Config
from conftest import PASSWORD, ROOT
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from test_tickets import assert_problem

from ticket_api.main import app
from ticket_api.models import Comment, Ticket, User
from ticket_api.seed import seed

SPEC = json.loads((ROOT / "docs/openapi-spec.json").read_text())


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_comments_are_added_in_order(client, make_ticket, user_id):
    url = f"/tickets/{make_ticket()['id']}/comments"
    assert client.get(url).json() == []
    for body in ("First", "Second"):
        response = client.post(url, json={"body": body})
        assert response.status_code == 201
    assert [c["body"] for c in client.get(url).json()] == ["First", "Second"]
    assert_problem(client.post(url, json={"body": " "}), 422)
    assert_problem(client.post(url, json={"body": "Hi", "author_id": 99}), 422)


def test_database_enforces_foreign_keys_and_status(db):
    with pytest.raises(IntegrityError):
        db.execute(
            text(
                "INSERT INTO comments (ticket_id, author_id, body, created_at) "
                "VALUES (9, 9, 'x', '2026-01-01')"
            )
        )
    db.rollback()
    db.add(User(name="A", email="a@example.com", password_hash="x"))
    db.commit()
    with pytest.raises(IntegrityError):
        db.execute(
            text(
                "INSERT INTO tickets (title, description, status, priority, requester_id,"
                " created_at, updated_at) VALUES ('t','d','bad','low',1,"
                "'2026-01-01','2026-01-01')"
            )
        )


def test_seed_runs_once_with_example_addresses(db):
    assert seed(db, PASSWORD) is True
    assert seed(db, PASSWORD) is False
    assert (db.query(User).count(), db.query(Ticket).count(), db.query(Comment).count()) == (
        3,
        8,
        3,
    )
    assert all(u.email.endswith("@example.com") for u in db.query(User))


def test_migrations_upgrade_and_downgrade_on_an_empty_database(tmp_path):
    url = f"sqlite:///{tmp_path}/empty.db"
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    command.check(config)
    tables = {"users", "tickets", "comments"}
    assert tables <= set(inspect(create_engine(url)).get_table_names())
    command.downgrade(config, "base")
    assert not tables & set(inspect(create_engine(url)).get_table_names())


def test_unexpected_error_hides_details(client, monkeypatch):
    monkeypatch.setattr("ticket_api.main.to_ticket", lambda _: 1 / 0)
    body = {"title": "Laptop", "description": "Broken"}
    problem = assert_problem(client.post("/tickets", json=body), 500)
    assert "division" not in json.dumps(problem)


def test_unknown_route_uses_problem_details(client):
    assert_problem(client.get("/nope"), 404)


def test_implementation_matches_the_contract():
    actual = app.openapi()
    assert set(actual["paths"]) == set(SPEC["paths"])
    for path, methods in SPEC["paths"].items():
        assert set(actual["paths"][path]) == set(methods), path
        for method, wanted in methods.items():
            got = actual["paths"][path][method]
            assert set(got["responses"]) == set(wanted["responses"]), (path, method)
            names = {p["name"] for p in wanted.get("parameters", [])}
            assert {p["name"] for p in got.get("parameters", [])} == names, (path, method)
    assert set(actual["components"]["schemas"]) == set(SPEC["components"]["schemas"])
    for name, schema in SPEC["components"]["schemas"].items():
        got = actual["components"]["schemas"][name]
        assert set(got["properties"]) == set(schema["properties"]), name
        assert set(got.get("required", [])) == set(schema["required"]), name


def test_exported_openapi_is_current():
    assert json.loads((ROOT / "docs/openapi.json").read_text()) == app.openapi()


def test_no_cors_headers_by_default():
    response = TestClient(app).get("/health", headers={"Origin": "http://localhost:5173"})
    assert "access-control-allow-origin" not in response.headers
