"""Ticket repository interface and in-memory implementation."""

from typing import Protocol

from ticket_service.errors import TicketNotFound, ValidationError
from ticket_service.models import Ticket


class TicketRepository(Protocol):
    """Storage contract used by the service layer."""

    def add(self, ticket: Ticket) -> None:
        """Store a new ticket; raise ValidationError if its id already exists."""
        ...

    def get(self, ticket_id: str) -> Ticket | None:
        """Return the ticket with the given id, or None when absent."""
        ...

    def list_all(self) -> list[Ticket]:
        """Return all stored tickets in insertion order."""
        ...

    def save(self, ticket: Ticket) -> None:
        """Replace an existing ticket; raise TicketNotFound if its id is unknown."""
        ...


class InMemoryTicketRepository:
    """Stores tickets by id in insertion order, with no I/O."""

    def __init__(self) -> None:
        self._tickets: dict[str, Ticket] = {}

    def add(self, ticket: Ticket) -> None:
        """Add a new ticket keyed by its id, rejecting a duplicate id."""
        if ticket.id in self._tickets:
            raise ValidationError(f"Ticket '{ticket.id}' already exists")
        self._tickets[ticket.id] = ticket

    def get(self, ticket_id: str) -> Ticket | None:
        """Return the ticket with the given id, or None when absent."""
        return self._tickets.get(ticket_id)

    def list_all(self) -> list[Ticket]:
        """Return a new list of tickets in insertion order."""
        return list(self._tickets.values())

    def save(self, ticket: Ticket) -> None:
        """Replace the existing ticket with the same id, or raise TicketNotFound."""
        if ticket.id not in self._tickets:
            raise TicketNotFound(ticket.id)
        self._tickets[ticket.id] = ticket
