"""Synthetic data only. Refuses to write into a database that already has users."""

import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from ticket_api.database import SessionLocal
from ticket_api.models import Comment, Ticket, User
from ticket_api.security import hasher

USERS = [
    ("Asha Example", "asha", "employee"),
    ("Ben Example", "ben", "employee"),
    ("Chen Example", "chen", "agent"),
]
TICKETS = [
    ("Laptop does not start", "The power light blinks twice.", "open", "high", 1, "hardware"),
    (
        "VPN disconnects often",
        "Drops every ten minutes on Wi-Fi.",
        "in_progress",
        "high",
        2,
        "network",
    ),
    ("Request a second monitor", "For the desk near the window.", "open", "low", 3, "hardware"),
    ("Email signature is wrong", "Shows the old job title.", "resolved", "low", 1, "software"),
    (
        "Cannot open shared drive",
        "Access denied since this morning.",
        "open",
        "medium",
        2,
        "access",
    ),
    ("Printer jams on floor 2", "Every third page.", "closed", "medium", 3, "hardware"),
    (
        "Reset calendar sync",
        "Phone calendar stopped updating.",
        "in_progress",
        "medium",
        1,
        "software",
    ),
    ("Keyboard keys stick", "Space and Enter stick.", "open", "low", 2, "hardware"),
]


def seed(db: Session, password: str) -> bool:
    if db.scalar(select(User.id).limit(1)):
        return False
    users = [
        User(name=n, email=f"{e}@example.com", role=r, password_hash=hasher.hash(password))
        for n, e, r in USERS
    ]
    db.add_all(users)
    db.flush()
    tickets = [
        Ticket(
            title=t,
            description=d,
            status=s,
            priority=p,
            category=c,
            requester_id=users[r - 1].id,
        )
        for t, d, s, p, r, c in TICKETS
    ]
    db.add_all(tickets)
    db.flush()
    notes = [(1, 1, "Checked the client version."), (1, 2, "Also at home."), (3, 1, "Fixed.")]
    db.add_all(
        Comment(ticket_id=tickets[t].id, author_id=users[a - 1].id, body=b) for t, a, b in notes
    )
    db.commit()
    return True


if __name__ == "__main__":
    seed_password = os.getenv("SEED_PASSWORD", "")
    if len(seed_password) < 12:
        raise SystemExit("Set SEED_PASSWORD to at least 12 characters.")
    with SessionLocal() as session:
        print(
            "Seeded."
            if seed(session, seed_password)
            else "Database already has users; nothing changed."
        )
