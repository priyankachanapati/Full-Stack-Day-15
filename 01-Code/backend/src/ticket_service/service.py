"""Application service for tickets."""

import unicodedata
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from types import MappingProxyType
from uuid import uuid4

from ticket_service.errors import InvalidTransition, TicketNotFound, ValidationError
from ticket_service.models import Priority, Status, Ticket
from ticket_service.repository import TicketRepository

Clock = Callable[[], datetime]

ALLOWED_TRANSITIONS = MappingProxyType(
    {
        Status.OPEN: frozenset({Status.IN_PROGRESS, Status.CLOSED}),
        Status.IN_PROGRESS: frozenset({Status.OPEN, Status.RESOLVED}),
        Status.RESOLVED: frozenset({Status.IN_PROGRESS, Status.CLOSED}),
        Status.CLOSED: frozenset(),
    }
)


class TicketService:
    """Domain rules coordinating ticket storage with an injected clock."""

    def __init__(self, repository: TicketRepository, clock: Clock) -> None:
        self._repository = repository
        self._clock = clock

    @staticmethod
    def _coerce_priority(value: Priority | str) -> Priority:
        """Convert a priority value to the enum, wrapping invalid values."""
        try:
            return Priority(value)
        except ValueError as exc:
            raise ValidationError(f"Unknown priority: {value!r}") from exc

    @staticmethod
    def _coerce_status(value: Status | str) -> Status:
        """Convert a status value to the enum, wrapping invalid values."""
        try:
            return Status(value)
        except ValueError as exc:
            raise ValidationError(f"Unknown status: {value!r}") from exc

    def create_ticket(
        self,
        title: str,
        description: str,
        priority: Priority | str = Priority.MEDIUM,
    ) -> Ticket:
        """Create and persist a new open ticket with a single clock read."""
        if all(char.isspace() or unicodedata.category(char) == "Cf" for char in title):
            raise ValidationError("Ticket title cannot be blank")

        target_priority = self._coerce_priority(priority)
        now = self._clock()
        ticket = Ticket(
            id=str(uuid4()),
            title=title,
            description=description,
            priority=target_priority,
            status=Status.OPEN,
            created_at=now,
            updated_at=now,
        )
        self._repository.add(ticket)
        return ticket

    def get_ticket(self, ticket_id: str) -> Ticket:
        """Return the ticket with the given id, or raise TicketNotFound."""
        ticket = self._repository.get(ticket_id)
        if ticket is None:
            raise TicketNotFound(ticket_id)
        return ticket

    def list_tickets(self) -> list[Ticket]:
        """Return all stored tickets."""
        return self._repository.list_all()

    def filter_tickets(
        self,
        status: Status | str | None = None,
        priority: Priority | str | None = None,
    ) -> list[Ticket]:
        """Return tickets matching every supplied filter."""
        wanted_status = self._coerce_status(status) if status is not None else None
        wanted_priority = self._coerce_priority(priority) if priority is not None else None
        return [
            ticket
            for ticket in self._repository.list_all()
            if (wanted_status is None or ticket.status == wanted_status)
            and (wanted_priority is None or ticket.priority == wanted_priority)
        ]

    def update_status(self, ticket_id: str, new_status: Status | str) -> Ticket:
        """Apply an allowed transition and persist a new ticket snapshot."""
        ticket = self.get_ticket(ticket_id)
        target = self._coerce_status(new_status)
        if target not in ALLOWED_TRANSITIONS[ticket.status]:
            raise InvalidTransition(ticket.status, target)

        updated = replace(ticket, status=target, updated_at=self._clock())
        self._repository.save(updated)
        return updated
