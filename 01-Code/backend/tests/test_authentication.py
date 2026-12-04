from datetime import UTC, datetime, timedelta

import jwt
import pytest
from conftest import PASSWORD
from fastapi.testclient import TestClient
from test_tickets import assert_problem

from ticket_api import security
from ticket_api.main import app
from ticket_api.models import User

NEW = {"name": "Dana", "email": "Dana@Example.com", "password": PASSWORD}


def login(client, email="asha@example.com", password=PASSWORD):
    return client.post("/token", data={"username": email, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_login_and_me(anonymous):
    created = anonymous.post("/users", json=NEW)
    assert created.status_code == 201
    assert created.json()["role"] == "employee"
    token = login(anonymous, " DANA@example.com ").json()
    assert (token["token_type"], token["expires_in"]) == ("bearer", 1800)
    me = anonymous.get("/users/me", headers=bearer(token["access_token"]))
    assert me.json()["email"] == "dana@example.com"


def test_password_is_stored_only_as_argon2_hash(anonymous, db):
    response = anonymous.post("/users", json=NEW)
    stored = db.query(User).one().password_hash
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored
    assert "password" not in response.text
    assert security.hasher.hash(PASSWORD) != stored  # a new salt each time


@pytest.mark.parametrize(
    "changes",
    [{"password": "too-short"}, {"password": "x" * 129}, {"role": "agent"}, {"email": "no"}],
)
def test_registration_rejects_bad_input(anonymous, db, changes):
    response = anonymous.post("/users", json=NEW | changes)
    assert_problem(response, 422)
    assert db.query(User).count() == 0
    assert changes.get("password", "n/a") not in response.text


def test_duplicate_email_is_409(anonymous):
    anonymous.post("/users", json=NEW)
    assert_problem(anonymous.post("/users", json=NEW), 409)


def test_wrong_password_and_unknown_email_look_the_same(anonymous, people):
    wrong, unknown = login(anonymous, password="wrong"), login(anonymous, "nobody@example.com")
    assert_problem(wrong, 401)
    assert wrong.headers["www-authenticate"] == "Bearer"
    assert wrong.json() == unknown.json()


def test_migrated_user_without_password_cannot_sign_in(anonymous, db):
    db.add(User(name="Old", email="old@example.com", password_hash=""))
    db.commit()
    assert_problem(login(anonymous, "old@example.com", ""), 422)
    assert_problem(login(anonymous, "old@example.com", "anything"), 401)


def test_token_claims(people):
    token = people["owner"]["headers"]["Authorization"].removeprefix("Bearer ")
    claims = jwt.decode(token, options={"verify_signature": False})
    assert set(claims) == {"sub", "iss", "iat", "exp"}
    assert (claims["sub"], claims["iss"]) == (str(people["owner"]["id"]), "ticket-api")
    assert claims["exp"] - claims["iat"] == 1800
    assert jwt.get_unverified_header(token)["alg"] == "HS256"


def _token(secret=None, algorithm="HS256", without=None, **changes) -> str:
    now = datetime.now(UTC)
    claims = {"sub": "1", "iss": "ticket-api", "iat": now, "exp": now + timedelta(minutes=5)}
    claims |= changes
    claims.pop(without, None)
    return jwt.encode(claims, secret or security.jwt_secret(), algorithm=algorithm)


BAD_TOKENS = {
    "garbage": lambda: "not-a-token",
    "expired": lambda: _token(exp=datetime.now(UTC) - timedelta(seconds=1)),
    "wrong secret": lambda: _token(secret="x" * 48),
    "alg none": lambda: jwt.encode(
        {"sub": "1", "iss": "ticket-api", "iat": 1, "exp": 9999999999}, None, algorithm="none"
    ),
    "other algorithm": lambda: _token(algorithm="HS512"),
    "wrong issuer": lambda: _token(iss="someone-else"),
    "no expiry": lambda: _token(without="exp"),
    "no subject": lambda: _token(without="sub"),
    "subject not a number": lambda: _token(sub="admin"),
    "deleted user": lambda: _token(sub="999"),
}


@pytest.mark.parametrize("kind", BAD_TOKENS)
def test_invalid_tokens_are_401(anonymous, people, kind):
    response = anonymous.get("/tickets", headers=bearer(BAD_TOKENS[kind]()))
    assert_problem(response, 401)
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer"}]
)
def test_missing_or_malformed_header_is_401(anonymous, headers):
    assert_problem(anonymous.get("/tickets", headers=headers), 401)


@pytest.mark.parametrize("secret", ["", "short"])
def test_app_refuses_to_start_without_a_proper_secret(monkeypatch, secret):
    monkeypatch.setenv("JWT_SECRET", secret)
    with pytest.raises(RuntimeError, match="JWT_SECRET"), TestClient(app):
        pass


def test_security_headers_and_docs_are_off_by_default(anonymous):
    response = anonymous.get("/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    assert_problem(anonymous.get("/docs"), 404)
    assert_problem(anonymous.get("/openapi.json"), 404)
