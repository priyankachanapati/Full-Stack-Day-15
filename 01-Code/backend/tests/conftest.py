import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from ai_fakes import FakeProvider
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from ticket_api import security
from ticket_api.database import get_session, make_engine
from ticket_api.main import app, get_agent_client, get_provider
from ticket_api.models import User

ROOT = Path(__file__).parents[1]


@pytest.fixture(autouse=True)
def settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", secrets.token_urlsafe(48))
    monkeypatch.delenv("ACCESS_TOKEN_MINUTES", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)  # tests never reach a real provider
    monkeypatch.setenv("AI_MAX_RETRIES", "2")


@pytest.fixture
def provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Session]:
    """A real SQLite file created by the migrations, separate from the development database."""
    url = f"sqlite:///{tmp_path}/test.db"
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    engine = make_engine(url)
    with sessionmaker(bind=engine)() as session:
        yield session
    engine.dispose()


@pytest.fixture
def anonymous(db: Session, provider: FakeProvider) -> Iterator[TestClient]:
    factory = sessionmaker(bind=db.get_bind())

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override
    app.dependency_overrides[get_provider] = lambda: provider
    app.dependency_overrides[get_agent_client] = lambda: None  # agent tests set their own model
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


PASSWORD = "correct-horse-battery"


def add_user(db: Session, name: str, role: str) -> dict:
    """Creates a user and returns the id with an Authorization header for it."""
    user = User(
        name=name,
        email=f"{name.lower()}@example.com",
        role=role,
        password_hash=security.hasher.hash(PASSWORD),
    )
    db.add(user)
    db.commit()
    return {"id": user.id, "headers": {"Authorization": f"Bearer {security.create_token(user.id)}"}}


@pytest.fixture
def people(db: Session) -> dict[str, dict]:
    return {
        "owner": add_user(db, "Asha", "employee"),
        "other": add_user(db, "Ben", "employee"),
        "agent": add_user(db, "Chen", "agent"),
    }


@pytest.fixture
def client(anonymous: TestClient, people) -> TestClient:
    """Signed in as the employee who owns the tickets made in the test."""
    anonymous.headers.update(people["owner"]["headers"])
    return anonymous


@pytest.fixture
def user_id(people) -> int:
    return people["owner"]["id"]


@pytest.fixture
def make_ticket(client: TestClient):
    def make(**changes) -> dict:
        body = {"title": "Laptop", "description": "Will not start"}
        response = client.post("/tickets", json=body | changes)
        assert response.status_code == 201, response.text
        return response.json()

    return make
