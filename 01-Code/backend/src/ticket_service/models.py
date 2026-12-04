"""Domain models for tickets."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Status(StrEnum):
    """Ticket lifecycle states."""

    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class Priority(StrEnum):
    """Ticket priorities."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True, slots=True)
class Ticket:
    """Immutable ticket snapshot; updates produce a new instance."""

    id: str
    title: str
    description: str
    priority: Priority
    status: Status
    created_at: datetime
    updated_at: datetime
