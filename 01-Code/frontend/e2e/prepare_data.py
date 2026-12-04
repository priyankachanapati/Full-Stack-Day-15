"""Prepared end-to-end data: one ticket long past its SLA, one new, one finished late, one of another user."""

import os
from datetime import timedelta

from ticket_api.database import SessionLocal
from ticket_api.models import Ticket, User, utc_now
from ticket_api.security import hasher

now = utc_now()
old = now - timedelta(days=30)
with SessionLocal() as db:
    password = hasher.hash(os.environ["E2E_PASSWORD"])
    asha = User(name="Asha Example", email="asha@example.com", role="employee", password_hash=password)
    ben = User(name="Ben Example", email="ben@example.com", role="employee", password_hash=password)
    chen = User(name="Chen Example", email="chen@example.com", role="agent", password_hash=password)
    db.add_all([asha, ben, chen])
    db.flush()
    rows = [
        ("Server room too warm", "high", "open", old, asha),
        ("Request a headset", "low", "open", now, asha),
        ("Old password reset", "high", "resolved", old, asha),
        ("VPN drops", "medium", "in_progress", old, ben),
    ]
    for title, priority, status, created, user in rows:
        db.add(
            Ticket(
                title=title,
                description="Prepared for the end-to-end test.",
                priority=priority,
                status=status,
                requester_id=user.id,
                created_at=created,
                updated_at=created,
            )
        )
    db.commit()
