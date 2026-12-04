"""Approval records for write actions. Enforced here, in code: a prompt cannot approve anything.

- Only the signed-in owner of a proposal can approve or reject it (REST API with their JWT).
- An approval covers one ticket and one exact comment text (SHA-256), expires after a few
  minutes and is used once: the status changes from approved to executed in one UPDATE.
"""

import secrets
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from ticket_api import models
from ticket_api.agent.audit import digest

APPROVAL_MINUTES = 10


class ApprovalError(Exception):
    """The approval is missing, belongs to someone else, does not match, or was used."""


def propose(
    db: Session, *, user: models.User, ticket_id: int, body: str, trace_id: str, now: datetime
) -> models.AgentAction:
    action = models.AgentAction(
        id=secrets.token_hex(16),
        trace_id=trace_id,
        user_id=user.id,
        ticket_id=ticket_id,
        tool="add_comment",
        body=body,
        body_sha256=digest(body),
        status="pending",
        created_at=now,
        expires_at=now + timedelta(minutes=APPROVAL_MINUTES),
    )
    db.add(action)
    db.commit()
    return action


def _owned(db: Session, action_id: str, user: models.User) -> models.AgentAction:
    action = db.get(models.AgentAction, action_id)
    if action is None or action.user_id != user.id:
        raise ApprovalError("No such approval request for you.")
    return action


def _expire_if_due(db: Session, action: models.AgentAction, now: datetime) -> None:
    if action.status in ("pending", "approved") and now >= action.expires_at:
        action.status = "expired"
        db.commit()


def decide(
    db: Session, *, action_id: str, user: models.User, approve: bool, now: datetime
) -> models.AgentAction:
    """The human decision. Called only from the authenticated REST endpoint."""
    action = _owned(db, action_id, user)
    _expire_if_due(db, action, now)
    if action.status != "pending":
        raise ApprovalError(f"This request is already {action.status}.")
    action.status = "approved" if approve else "rejected"
    action.decided_at = now
    db.commit()
    return action


def consume(
    db: Session,
    *,
    action_id: str,
    user: models.User,
    ticket_id: int,
    body: str,
    now: datetime,
) -> models.AgentAction:
    """Checks that a human approved exactly this write, then marks the approval used.
    The caller adds the comment in the same transaction and commits."""
    action = _owned(db, action_id, user)
    _expire_if_due(db, action, now)
    if action.status != "approved":
        raise ApprovalError(f"Not approved (status: {action.status}).")
    if action.ticket_id != ticket_id or action.body_sha256 != digest(body):
        raise ApprovalError("The approval was given for a different ticket or comment text.")
    used = db.execute(
        update(models.AgentAction)
        .where(models.AgentAction.id == action_id, models.AgentAction.status == "approved")
        .values(status="executed")
    )
    if used.rowcount != 1:  # someone else used it between the check and now
        db.rollback()
        raise ApprovalError("This approval was already used.")
    return action
