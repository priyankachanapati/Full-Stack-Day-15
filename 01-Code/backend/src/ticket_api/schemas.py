from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, model_validator

Status = Literal["open", "in_progress", "resolved", "closed"]
Priority = Literal["low", "medium", "high"]
Category = Literal["access", "hardware", "software", "network", "facilities", "other"]
Role = Literal["employee", "agent"]


def _text(minimum: int, maximum: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=minimum, max_length=maximum)
    ]


Title = _text(3, 100)
Description = _text(1, 2000)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Health(BaseModel):
    status: str


class UserCreate(Input):
    name: _text(1, 100)
    email: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            to_lower=True,
            max_length=254,
            pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        ),
    ]
    password: Annotated[SecretStr, Field(min_length=12, max_length=128)]


class User(Output):
    id: int
    name: str
    email: str
    role: Role


class Token(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class TicketCreate(Input):
    title: Title
    description: Description
    priority: Priority = "medium"
    category: Category = "other"


class TicketUpdate(Input):
    title: Title | None = None
    description: Description | None = None
    priority: Priority | None = None
    category: Category | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "TicketUpdate":
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Fields cannot be null")
        return self


class StatusUpdate(Input):
    status: Status


class Ticket(Output):
    id: int
    title: str
    description: str
    status: Status
    priority: Priority
    category: Category
    requester_id: int
    requester_name: str
    due_at: datetime
    is_overdue: bool
    allowed_transitions: list[Status]
    created_at: datetime
    updated_at: datetime


class TicketPage(BaseModel):
    items: list[Ticket]
    total: int
    limit: int
    offset: int


class Dashboard(BaseModel):
    total: int
    open: int
    in_progress: int
    resolved: int
    closed: int
    overdue: int
    sla_hours: dict[Priority, int]


class CommentCreate(Input):
    body: _text(1, 1000)


class Comment(Output):
    id: int
    ticket_id: int
    author_id: int
    author_name: str
    body: str
    created_at: datetime


class TriageSuggestion(BaseModel):
    category: Category
    priority: Priority
    reply: str
    reason: str
    confidence: float


class TokenUsage(BaseModel):
    input_tokens: int
    output_tokens: int


class Triage(BaseModel):
    """An AI suggestion, or status "unavailable" with no suggestion: then triage manually."""

    request_id: str
    status: Literal["ok", "unavailable"]
    suggestion: TriageSuggestion | None
    message: str
    provider: str
    model: str
    prompt_version: str
    attempts: int
    latency_ms: int
    usage: TokenUsage
    pii_masked: dict[Literal["emails", "phones"], int]


Decision = Literal["accepted", "edited", "rejected", "manual"]


class TriageDecisionCreate(Input):
    """The human's final values. The server decides whether this was accepted or edited."""

    request_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None
    rejected: bool = False
    category: Category
    priority: Priority
    reply: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


class TriageDecisionResult(BaseModel):
    request_id: str
    decision: Decision
    ticket: Ticket
    comment_id: int | None


class TriageLogEntry(Output):
    request_id: str
    ticket_id: int
    created_at: datetime
    provider: str
    model: str
    prompt_version: str
    status: str
    error_kind: str | None
    attempts: int
    input_tokens: int
    output_tokens: int
    latency_ms: int
    emails_masked: int
    phones_masked: int
    suggested_category: Category | None
    suggested_priority: Priority | None
    confidence: float | None
    decision: Decision | None
    final_category: Category | None
    final_priority: Priority | None
    reply_changed: bool | None


class ChatMessage(Input):
    role: Literal["user", "assistant"]
    content: _text(1, 4000)


class ChatRequest(Input):
    messages: Annotated[list[ChatMessage], Field(min_length=1, max_length=20)]

    @model_validator(mode="after")
    def ends_with_user(self) -> "ChatRequest":
        if self.messages[-1].role != "user":
            raise ValueError("The last message must come from the user")
        return self


class FieldError(BaseModel):
    field: str
    message: str


class Problem(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    errors: list[FieldError] = Field(default_factory=list)


# Day 15: Ticket Assistant agent


class AgentAskRequest(Input):
    message: _text(1, 1000)
    history: Annotated[list[ChatMessage], Field(max_length=10)] = []


class AgentToolCall(Output):
    """One line of the tool-call log. Arguments are already redacted."""

    tool: str
    source: str
    status: str
    approval: str
    wrote: bool
    duration_ms: int
    error: str | None
    arguments: dict
    created_at: datetime


class AgentPendingAction(Output):
    id: str
    ticket_id: int
    ticket_title: str
    body: str
    status: str
    expires_at: datetime


class AgentAskResponse(BaseModel):
    trace_id: str
    status: Literal["answered", "approval_required", "limit_reached", "failed"]
    answer: str
    pending_action: AgentPendingAction | None
    tool_calls: list[AgentToolCall]
    error_kind: str | None


class AgentDecisionRequest(Input):
    decision: Literal["approve", "reject"]
    execute: bool = Field(
        True,
        description="Approve and write in one step (the assistant page). False only records the "
        "approval, so another MCP client can make the call with the approval id.",
    )


class AgentDecisionResult(BaseModel):
    action_id: str
    trace_id: str
    status: Literal["approved", "rejected", "executed", "failed"]
    comment_id: int | None
    message: str
    tool_calls: list[AgentToolCall]
