"""Stores triage requests and human decisions. The human decision is always what is applied."""

from datetime import datetime

from sqlalchemy.orm import Session

from ticket_api import errors, models, schemas
from ticket_api.ai.triage import TriageResult, reply_hash

MESSAGES = {
    "ok": "AI suggestion ready. Review it: nothing changes until you save.",
    "unavailable": "AI triage is unavailable right now. Triage this ticket manually.",
}


def record_suggestion(
    db: Session, result: TriageResult, ticket_id: int, user_id: int, now: datetime
) -> None:
    suggestion = result.suggestion
    db.add(
        models.TriageLog(
            request_id=result.request_id,
            ticket_id=ticket_id,
            requested_by=user_id,
            created_at=now,
            provider=result.provider,
            model=result.model,
            prompt_version=result.prompt_version,
            status=result.status,
            error_kind=result.error_kind,
            attempts=result.attempts,
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
            latency_ms=result.latency_ms,
            emails_masked=result.emails_masked,
            phones_masked=result.phones_masked,
            suggested_category=suggestion.category if suggestion else None,
            suggested_priority=suggestion.priority if suggestion else None,
            suggested_reply_sha256=result.reply_sha256,
            confidence=suggestion.confidence if suggestion else None,
        )
    )
    db.commit()


def to_schema(result: TriageResult) -> schemas.Triage:
    suggestion = result.suggestion
    return schemas.Triage(
        request_id=result.request_id,
        status=result.status,
        suggestion=schemas.TriageSuggestion(**suggestion.model_dump()) if suggestion else None,
        message=MESSAGES[result.status],
        provider=result.provider,
        model=result.model,
        prompt_version=result.prompt_version,
        attempts=result.attempts,
        latency_ms=result.latency_ms,
        usage=schemas.TokenUsage(
            input_tokens=result.usage.input_tokens, output_tokens=result.usage.output_tokens
        ),
        pii_masked={"emails": result.emails_masked, "phones": result.phones_masked},
    )


def classify(
    log: models.TriageLog | None, data: schemas.TriageDecisionCreate, reply: str
) -> schemas.Decision:
    """accepted: every suggested value kept; edited: something changed; rejected: the agent
    turned the suggestion down; manual: there was no AI suggestion to decide about."""
    if log is None or log.status != "ok":
        return "manual"
    if data.rejected:
        return "rejected"
    kept = (
        data.category == log.suggested_category
        and data.priority == log.suggested_priority
        and reply_hash(reply) == log.suggested_reply_sha256
    )
    return "accepted" if kept else "edited"


def apply_decision(
    db: Session,
    ticket: models.Ticket,
    data: schemas.TriageDecisionCreate,
    user: models.User,
    now: datetime,
) -> tuple[models.TriageLog, schemas.Decision, models.Comment | None]:
    log = None
    if data.request_id is not None:
        log = db.get(models.TriageLog, data.request_id)
        if log is None or log.ticket_id != ticket.id:
            raise errors.NotFound("Triage request", 0)
        if log.decision is not None:
            raise errors.Conflict("A decision was already saved for this triage request.")
    decision = classify(log, data, data.reply)
    if log is None:  # manual triage without any AI request: still recorded
        log = models.TriageLog(
            request_id=models_uuid(),
            ticket_id=ticket.id,
            requested_by=user.id,
            created_at=now,
            provider="none",
            model="none",
            prompt_version="none",
            status="skipped",
            attempts=0,
            input_tokens=0,
            output_tokens=0,
            latency_ms=0,
            emails_masked=0,
            phones_masked=0,
        )
        db.add(log)

    log.decision = decision
    log.final_category, log.final_priority = data.category, data.priority
    log.reply_changed = (
        None
        if log.suggested_reply_sha256 is None
        else reply_hash(data.reply) != log.suggested_reply_sha256
    )
    log.decided_by, log.decided_at = user.id, now

    ticket.category, ticket.priority, ticket.updated_at = data.category, data.priority, now
    comment = None
    if data.reply:
        comment = models.Comment(ticket_id=ticket.id, author_id=user.id, body=data.reply)
        db.add(comment)
    db.commit()
    return log, decision, comment


def models_uuid() -> str:
    import uuid

    return uuid.uuid4().hex
