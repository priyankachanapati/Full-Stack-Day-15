"""Prepares a demo for MCP clients (MCP Inspector, Claude Code): a NEW SQLite database with
synthetic data, and an access token for one demo user written to a private file (mode 0600).
The token never appears in a command line, a config file or the Inspector UI.

Run:  cd backend && uv run python agent_eval/inspector_setup.py [asha|ben|chen]
"""

import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "inspector-demo"  # git-ignored


def main() -> None:
    who = sys.argv[1] if len(sys.argv) > 1 else "asha"
    DEMO.mkdir(exist_ok=True)
    secret_file = DEMO / "jwt-secret"
    if not secret_file.exists():
        secret_file.write_text(secrets.token_urlsafe(48))
        secret_file.chmod(0o600)
    os.environ["JWT_SECRET"] = secret_file.read_text()
    os.environ["DATABASE_URL"] = f"sqlite:///{DEMO}/demo.db"
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
    from alembic import command
    from alembic.config import Config

    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.upgrade(config, "head")

    from agent_data import make_tickets

    from ticket_api import models, security
    from ticket_api.database import SessionLocal

    with SessionLocal() as db:
        if db.query(models.User).count() == 0:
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
                    password_hash="!demo-no-login",  # nosec B106 - an invalid hash: this user cannot sign in
                )
                db.add(user)
                db.commit()
                people[key] = {"id": user.id}
            make_tickets(db, people)
        user = db.query(models.User).filter_by(email=f"{who}@example.com").one()
        token_file = DEMO / ".mcp-token"
        token_file.write_text(security.create_token(user.id))
        token_file.chmod(0o600)
        tickets = [(t.id, t.title, t.requester.name) for t in db.query(models.Ticket)]
    print(f"Demo user: {who}@example.com ({user.role}). Token file: {token_file} (0600)")
    print("Tickets:", tickets)
    print("MCP Inspector:  npx @modelcontextprotocol/inspector agent_eval/run_mcp_demo.sh")


if __name__ == "__main__":
    main()
