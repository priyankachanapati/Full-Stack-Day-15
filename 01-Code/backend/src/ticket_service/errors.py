"""Exceptions raised by the ticket service."""

from ticket_service.models import Status


class TicketError(Exception):
    """Base class for ticket domain errors."""


class TicketNotFound(TicketError):
    """Raised when no ticket exists for the requested id."""

    def __init__(self, ticket_id: str) -> None:
        self.ticket_id = ticket_id
        super().__init__(f"Ticket '{ticket_id}' not found")


class InvalidTransition(TicketError):
    """Raised when a requested status change is not allowed."""

    def __init__(self, current: Status, target: Status) -> None:
        self.current = current
        self.target = target
        super().__init__(f"Invalid transition from '{current}' to '{target}'")


class ValidationError(TicketError):
    """Raised for invalid input, such as blank titles or unknown enum values."""
