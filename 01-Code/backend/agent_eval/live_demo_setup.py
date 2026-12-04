"""Creates a NEW demo database for a live run of the Ticket Assistant in the browser:
synthetic users (password from DEMO_PASSWORD) and the controlled tickets, including the
prompt-injection ticket. Refuses to touch an existing database.

Run:  cd backend && DEMO_PASSWORD=... uv run python agent_eval/live_demo_setup.py live-demo/demo.db
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    target = (ROOT / sys.argv[1]).resolve()
    if target.exists():
        raise SystemExit(f"{target} exists; choose a new file.")
    password = os.environ.get("DEMO_PASSWORD", "")
    if len(password) < 12:
        raise SystemExit("Set DEMO_PASSWORD to at least 12 characters.")
    target.parent.mkdir(parents=True, exist_ok=True)
    os.environ["DATABASE_URL"] = f"sqlite:///{target}"
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
    from alembic import command
    from alembic.config import Config

    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.upgrade(config, "head")

    from agent_data import make_tickets

    from ticket_api import models
    from ticket_api.database import SessionLocal
    from ticket_api.security import hasher

    with SessionLocal() as db:
        people = {}
        for key, name, role in [
            ("owner", "Asha", "employee"),
            ("other", "Ben", "employee"),
            ("agent", "Chen", "agent"),
        ]:
            user = models.User(
                name=f"{name} Example",
                email=f"{name.lower()}@example.com",
                role=role,
                password_hash=hasher.hash(password),
            )
            db.add(user)
            db.commit()
            people[key] = {"id": user.id}
        print(make_tickets(db, people))


if __name__ == "__main__":
    main()
