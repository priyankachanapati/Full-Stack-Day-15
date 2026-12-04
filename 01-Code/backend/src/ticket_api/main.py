import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, Path, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from openai import AsyncOpenAI
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ticket_api import errors, models, schemas, security, sla
from ticket_api.agent import approvals as agent_approvals
from ticket_api.agent import audit as agent_audit
from ticket_api.agent import executor as agent_executor
from ticket_api.agent import runner as agent_runner
from ticket_api.ai import chat as ai_chat
from ticket_api.ai import logs as ai_logs
from ticket_api.ai import records
from ticket_api.ai.provider import Provider, ProviderError, build_provider
from ticket_api.ai.settings import AiSettings
from ticket_api.ai.triage import TriageService
from ticket_api.database import get_session
from ticket_api.security import CurrentUser, visible_to
from ticket_service.models import Status
from ticket_service.service import ALLOWED_TRANSITIONS

Db = Annotated[Session, Depends(get_session)]


def get_now() -> datetime:
    return models.utc_now()


Now = Annotated[datetime, Depends(get_now)]


@lru_cache
def get_provider() -> Provider | None:
    """The configured model provider, or None (no key): then only manual triage is offered."""
    return build_provider()


AiProvider = Annotated[Provider | None, Depends(get_provider)]


def get_triage_service(provider: AiProvider) -> TriageService:
    return TriageService(provider, max_retries=AiSettings.from_env().max_retries)


Triager = Annotated[TriageService, Depends(get_triage_service)]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    security.jwt_secret()  # refuse to start without a proper signing secret
    ai_logs.configure()
    yield


docs = os.getenv("ENABLE_DOCS") == "1"
app = FastAPI(
    title="Ticket API",
    version="2.3.0",
    lifespan=lifespan,
    docs_url="/docs" if docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if docs else None,
)
errors.register(app)

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PATCH"],
        expose_headers=["Retry-After"],
        allow_headers=["Authorization", "Content-Type"],
    )


@app.middleware("http")
async def security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


def to_ticket(ticket: models.Ticket, now: datetime) -> schemas.Ticket:
    allowed = ALLOWED_TRANSITIONS[Status(ticket.status)]
    return schemas.Ticket.model_validate(
        {
            **{c.name: getattr(ticket, c.name) for c in models.Ticket.__table__.columns},
            "requester_name": ticket.requester.name,
            "due_at": sla.due_at(ticket.priority, ticket.created_at),
            "is_overdue": sla.is_overdue(ticket.status, ticket.priority, ticket.created_at, now),
            "allowed_transitions": [s.value for s in Status if s in allowed],
        }
    )


def accessible_ticket(ticket_id: int, db: Db, user: CurrentUser) -> models.Ticket:
    """The only way an endpoint gets a ticket: it exists and the user may use it."""
    ticket = db.get(models.Ticket, ticket_id)
    if ticket is None:
        raise errors.NotFound("Ticket", ticket_id)
    if not security.can_access(user, ticket):
        raise errors.Forbidden("You can only use your own tickets.")
    return ticket


AccessibleTicket = Annotated[models.Ticket, Depends(accessible_ticket)]


@app.get("/health")
def health() -> schemas.Health:
    return schemas.Health(status="ok")


@app.post("/users", status_code=201, responses=errors.responses(409, 422))
def register(data: schemas.UserCreate, db: Db) -> schemas.User:
    """Everyone registers as an employee; the client cannot choose a role."""
    user = models.User(
        name=data.name,
        email=data.email,
        password_hash=security.hasher.hash(data.password.get_secret_value()),
        role="employee",
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise errors.Conflict("A user with this email already exists.") from exc
    return user


@app.post("/token", responses=errors.responses(401, 422))
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: Db) -> schemas.Token:
    user = security.authenticate(db, form.username, form.password)
    if user is None:
        raise errors.Unauthenticated("Email or password is not correct.")
    return schemas.Token(
        access_token=security.create_token(user.id),
        expires_in=int(security.token_lifetime().total_seconds()),
    )


@app.get("/users/me", responses=errors.responses(401))
def me(user: CurrentUser) -> schemas.User:
    return user


@app.get(
    "/users",
    dependencies=[Depends(security.require_agent)],
    responses=errors.responses(401, 403),
)
def list_users(db: Db) -> list[schemas.User]:
    return db.scalars(select(models.User).order_by(models.User.id)).all()


@app.get("/dashboard", responses=errors.responses(401))
def dashboard(db: Db, user: CurrentUser, now: Now) -> schemas.Dashboard:
    columns = select(models.Ticket.status, models.Ticket.priority, models.Ticket.created_at)
    rows = [tuple(row) for row in db.execute(visible_to(columns, user))]
    return schemas.Dashboard(**sla.summarise(rows, now), sla_hours=sla.SLA_HOURS)


@app.get("/tickets", responses=errors.responses(401, 422))
def list_tickets(
    db: Db,
    user: CurrentUser,
    now: Now,
    status: schemas.Status | None = None,
    priority: schemas.Priority | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> schemas.TicketPage:
    query = visible_to(select(models.Ticket), user)
    if status:
        query = query.where(models.Ticket.status == status)
    if priority:
        query = query.where(models.Ticket.priority == priority)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(models.Ticket.id.desc()).limit(limit).offset(offset))
    return schemas.TicketPage(
        items=[to_ticket(t, now) for t in rows], total=total, limit=limit, offset=offset
    )


@app.post("/tickets", status_code=201, responses=errors.responses(401, 422))
def create_ticket(
    data: schemas.TicketCreate, db: Db, user: CurrentUser, now: Now, response: Response
) -> schemas.Ticket:
    ticket = models.Ticket(
        **data.model_dump(), requester_id=user.id, status="open", created_at=now, updated_at=now
    )
    db.add(ticket)
    db.commit()
    response.headers["Location"] = f"/tickets/{ticket.id}"
    return to_ticket(ticket, now)


TICKET_ERRORS = (401, 403, 404, 422)


@app.get("/tickets/{ticket_id}", responses=errors.responses(*TICKET_ERRORS))
def get_ticket(ticket: AccessibleTicket, now: Now) -> schemas.Ticket:
    return to_ticket(ticket, now)


@app.patch("/tickets/{ticket_id}", responses=errors.responses(*TICKET_ERRORS))
def update_ticket(
    ticket: AccessibleTicket, data: schemas.TicketUpdate, db: Db, now: Now
) -> schemas.Ticket:
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(ticket, name, value)
    ticket.updated_at = now
    db.commit()
    return to_ticket(ticket, now)


@app.patch("/tickets/{ticket_id}/status", responses=errors.responses(*TICKET_ERRORS, 409))
def update_status(
    ticket: AccessibleTicket, data: schemas.StatusUpdate, db: Db, now: Now
) -> schemas.Ticket:
    if Status(data.status) not in ALLOWED_TRANSITIONS[Status(ticket.status)]:
        raise errors.Conflict(f"Status cannot change from {ticket.status} to {data.status}.")
    ticket.status = data.status
    ticket.updated_at = now
    db.commit()
    return to_ticket(ticket, now)


@app.get("/tickets/{ticket_id}/comments", responses=errors.responses(*TICKET_ERRORS))
def list_comments(ticket: AccessibleTicket) -> list[schemas.Comment]:
    return ticket.comments


@app.post(
    "/tickets/{ticket_id}/comments", status_code=201, responses=errors.responses(*TICKET_ERRORS)
)
def create_comment(
    ticket: AccessibleTicket, data: schemas.CommentCreate, db: Db, user: CurrentUser
) -> schemas.Comment:
    comment = models.Comment(ticket_id=ticket.id, author_id=user.id, body=data.body)
    db.add(comment)
    db.commit()
    return comment


@app.post(
    "/tickets/{ticket_id}/triage",
    dependencies=[Depends(security.require_agent)],
    responses=errors.responses(*TICKET_ERRORS),
)
def triage_ticket(
    ticket: AccessibleTicket, db: Db, user: CurrentUser, now: Now, triager: Triager
) -> schemas.Triage:
    """Suggests category, priority and a reply. Changes nothing on the ticket."""
    result = triager.suggest(ticket.title, ticket.description)
    records.record_suggestion(db, result, ticket.id, user.id, now)
    return records.to_schema(result)


@app.post(
    "/tickets/{ticket_id}/triage/decision",
    dependencies=[Depends(security.require_agent)],
    responses=errors.responses(*TICKET_ERRORS, 409),
)
def save_triage_decision(
    ticket: AccessibleTicket,
    data: schemas.TriageDecisionCreate,
    db: Db,
    user: CurrentUser,
    now: Now,
) -> schemas.TriageDecisionResult:
    """Applies the agent's final category, priority and reply, and logs the decision."""
    log, decision, comment = records.apply_decision(db, ticket, data, user, now)
    return schemas.TriageDecisionResult(
        request_id=log.request_id,
        decision=decision,
        ticket=to_ticket(ticket, now),
        comment_id=comment.id if comment else None,
    )


@app.get(
    "/triage-log",
    dependencies=[Depends(security.require_agent)],
    responses=errors.responses(401, 403, 422),
)
def triage_log(
    db: Db, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[schemas.TriageLogEntry]:
    query = select(models.TriageLog).order_by(models.TriageLog.created_at.desc()).limit(limit)
    return db.scalars(query).all()


@app.post(
    "/chat",
    dependencies=[Depends(security.get_current_user)],
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Newline-delimited JSON events",
            "content": {"application/x-ndjson": {}},
        },
        **errors.responses(401, 422, 429, 503),
    },
)
async def chat(
    data: schemas.ChatRequest, request: Request, provider: AiProvider
) -> StreamingResponse:
    """Streams the assistant's answer as delta events, then a done or error event."""
    if provider is None:
        raise errors.ServiceUnavailable("The AI assistant is not configured on this server.")
    history = [m.model_dump() for m in data.messages]
    try:
        first, events = await ai_chat.open_stream(provider, history)
    except ProviderError as exc:
        if exc.kind == "rate_limited":
            wait = int(exc.retry_after or 10)
            message = "The AI assistant is busy. Try again shortly."
            raise errors.TooManyRequests(message, wait) from exc
        raise errors.ServiceUnavailable(
            "The AI assistant is not available right now. Try again later.", 30
        ) from exc
    return StreamingResponse(
        ai_chat.relay(first, events, provider, request.is_disconnected),
        media_type="application/x-ndjson",
    )


# Day 15: Ticket Assistant agent (OpenAI Agents SDK + Groq + ticket MCP server)


@lru_cache
def get_agent_settings() -> agent_runner.AgentSettings:
    return agent_runner.AgentSettings.from_env()


AgentConfig = Annotated[agent_runner.AgentSettings, Depends(get_agent_settings)]


@lru_cache
def get_agent_client() -> AsyncOpenAI | None:
    """The model client for the agent, or None without GROQ_API_KEY."""
    return agent_runner.build_client(get_agent_settings())


AgentClient = Annotated[AsyncOpenAI | None, Depends(get_agent_client)]


def trace_calls(db: Session, trace_id: str) -> list[schemas.AgentToolCall]:
    query = select(models.AgentToolCall).where(models.AgentToolCall.trace_id == trace_id)
    rows = db.scalars(query.order_by(models.AgentToolCall.id)).all()
    return [
        schemas.AgentToolCall.model_validate(
            {**row.__dict__, "arguments": json.loads(row.arguments)}
        )
        for row in rows
    ]


def pending_out(action: models.AgentAction, db: Session) -> schemas.AgentPendingAction:
    ticket = db.get(models.Ticket, action.ticket_id)
    return schemas.AgentPendingAction(
        id=action.id,
        ticket_id=action.ticket_id,
        ticket_title=ticket.title if ticket else "",
        body=action.body,
        status=action.status,
        expires_at=action.expires_at,
    )


@app.post("/agent/ask", responses=errors.responses(401, 422, 503))
async def agent_ask(
    data: schemas.AgentAskRequest,
    db: Db,
    user: CurrentUser,
    client: AgentClient,
    settings: AgentConfig,
) -> schemas.AgentAskResponse:
    """Runs the Ticket Assistant for the signed-in person. Read tools run directly; a comment is
    only proposed (status approval_required) and needs the person's decision."""
    if client is None:
        raise errors.ServiceUnavailable("The Ticket Assistant is not configured on this server.")
    history = [m.model_dump() for m in data.history]
    reply = await agent_runner.ask(db, user, data.message, history, client, settings, get_now)
    return schemas.AgentAskResponse(
        trace_id=reply.trace_id,
        status=reply.status,
        answer=reply.answer,
        pending_action=pending_out(reply.pending, db) if reply.pending else None,
        tool_calls=trace_calls(db, reply.trace_id),
        error_kind=reply.error_kind,
    )


@app.post("/agent/actions/{action_id}/decision", responses=errors.responses(401, 404, 409, 422))
async def agent_decision(
    action_id: Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")],
    data: schemas.AgentDecisionRequest,
    db: Db,
    user: CurrentUser,
    now: Now,
    settings: AgentConfig,
) -> schemas.AgentDecisionResult:
    """The human approval step. Only the person who asked can decide; the decision is the only
    way an approval is created. Approve + execute writes through the ticket MCP server."""
    action = db.get(models.AgentAction, action_id)
    if action is None or action.user_id != user.id:
        raise errors.ApiError(404, "not-found", "Not found", "No such approval request.")
    try:
        action = agent_approvals.decide(
            db, action_id=action_id, user=user, approve=data.decision == "approve", now=now
        )
    except agent_approvals.ApprovalError as exc:
        raise errors.Conflict(str(exc)) from exc
    approval = "approved" if data.decision == "approve" else "rejected"
    agent_audit.record(
        db,
        trace_id=action.trace_id,
        user_id=user.id,
        source="human",
        tool="approval_decision",
        arguments={"action_id": action.id[:8] + "...", "ticket_id": action.ticket_id},
        status="ok",
        approval=approval,
        duration_ms=0,
        now=now,
    )
    status, comment_id, message = approval, None, f"The comment was {approval}; nothing written."
    if data.decision == "approve" and not data.execute:
        message = "Approved. An MCP client can now call add_comment with this approval id."
    if data.decision == "approve" and data.execute:
        written, comment_id, message = await agent_executor.execute(db, user, action, settings)
        status = "executed" if written else "failed"
    return schemas.AgentDecisionResult(
        action_id=action.id,
        trace_id=action.trace_id,
        status=status,
        comment_id=comment_id,
        message=message,
        tool_calls=trace_calls(db, action.trace_id),
    )


@app.get("/agent/traces/{trace_id}", responses=errors.responses(401, 404, 422))
def agent_trace(
    trace_id: Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")], db: Db, user: CurrentUser
) -> list[schemas.AgentToolCall]:
    """The tool-call log of one request. Employees see their own traces; agents see all."""
    calls = trace_calls(db, trace_id)
    owner = db.scalar(
        select(models.AgentToolCall.user_id).where(models.AgentToolCall.trace_id == trace_id)
    )
    if not calls or (user.role != "agent" and owner != user.id):
        raise errors.ApiError(404, "not-found", "Not found", "No such trace.")
    return calls


def custom_openapi() -> dict:
    if app.openapi_schema is None:
        spec = get_openapi(title=app.title, version=app.version, routes=app.routes)
        parts = spec["components"]["schemas"]
        problem = dict(errors.PROBLEM_SCHEMA)
        parts.update(problem.pop("$defs"))
        parts["Problem"] = problem
        for unused in ("HTTPValidationError", "ValidationError"):
            parts.pop(unused, None)
        app.openapi_schema = spec
    return app.openapi_schema


app.openapi = custom_openapi
