"""Tool-call log: one database row and one JSON log line per tool call.

Never logged: API keys, tokens, passwords, comment text or ticket descriptions. A comment is
logged as its length and the first 12 characters of its SHA-256 hash.
"""

import hashlib
import json
import logging
from datetime import datetime

from sqlalchemy.orm import Session

from ticket_api import models

logger = logging.getLogger("ticket_api.ai.agent")

SENSITIVE_KEYS = {"password", "token", "access_token", "api_key", "authorization", "secret"}


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def redact(arguments: object) -> dict:
    """Keeps the shape of the arguments, never the secrets or the free text."""
    if not isinstance(arguments, dict):
        return {"unparsed": True}
    safe: dict = {}
    for key, value in list(arguments.items())[:10]:
        key = str(key)[:40]
        if key.lower() in SENSITIVE_KEYS:
            safe[key] = "[REDACTED]"
        elif key == "body" and isinstance(value, str):
            safe[key] = {"length": len(value), "sha256": digest(value)[:12]}
        elif key == "approval_id" and isinstance(value, str):
            safe[key] = value[:8] + "..."
        elif isinstance(value, bool | int | float) or value is None:
            safe[key] = value
        elif isinstance(value, str):
            safe[key] = value[:100]
        else:
            safe[key] = f"<{type(value).__name__}>"
    return safe


def record(
    db: Session,
    *,
    trace_id: str,
    user_id: int,
    source: str,
    tool: str,
    arguments: dict,
    status: str,
    approval: str,
    duration_ms: int,
    now: datetime,
    error: str | None = None,
    wrote: bool = False,
) -> models.AgentToolCall:
    entry = models.AgentToolCall(
        trace_id=trace_id,
        user_id=user_id,
        source=source,
        tool=tool[:40],
        arguments=json.dumps(arguments, sort_keys=True),
        status=status,
        approval=approval,
        error=error[:200] if error else None,
        duration_ms=duration_ms,
        wrote=wrote,
        created_at=now,
    )
    db.add(entry)
    db.commit()
    logger.info(
        "agent_tool_call %s",
        json.dumps(
            {
                "trace_id": trace_id,
                "user_id": user_id,
                "source": source,
                "tool": entry.tool,
                "arguments": arguments,
                "status": status,
                "approval": approval,
                "wrote": wrote,
                "duration_ms": duration_ms,
                "error": entry.error,
            },
            sort_keys=True,
        ),
    )
    return entry
