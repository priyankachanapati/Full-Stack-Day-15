"""Ticket Assistant agent: OpenAI Agents SDK + Groq (OpenAI-compatible endpoint) + the ticket MCP
server over stdio.

One request = one trace id. The SDK runs the agent loop (model -> tool calls -> model ...). This
module adds the limits and the safety rules around it:

- max steps (SDK `max_turns`), max tool calls (hook), a time limit for the whole run, timeouts for
  each model call and each MCP call;
- `add_comment` needs approval (SDK `require_approval`): the run stops before the tool runs, and
  this module turns the paused call into a pending approval record. Only the signed-in person
  can approve it, through the REST API. The MCP server checks that approval again before writing;
- a paused add_comment is only accepted if the person's own message asked for a comment, and a
  model cannot pass an approval id;
- every outcome is logged against the trace id (see `audit.py`). The MCP server logs each tool
  call it executes; the runner logs the paused and refused calls and the run's end.

Groq note: Groq has no Responses API, so the SDK runs through `OpenAIChatCompletionsModel`.
SDK tracing is switched off: it would upload traces to OpenAI, and we have no OpenAI account.
"""

import asyncio
import json
import os
import re
import secrets
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import openai
from agents import (
    Agent,
    AgentsException,
    MaxTurnsExceeded,
    ModelBehaviorError,
    ModelSettings,
    OpenAIChatCompletionsModel,
    RunHooks,
    Runner,
    set_tracing_disabled,
)
from agents.mcp import MCPServerStdio
from openai import AsyncOpenAI
from openai.types.shared import Reasoning
from pydantic import ValidationError
from sqlalchemy.orm import Session

import ticket_api
from ticket_api import models, security
from ticket_api.agent import approvals, audit
from ticket_api.agent.tools import AddCommentArgs

set_tracing_disabled(True)

PROMPT_VERSION = "ticket-assistant-v1"
PROMPT = (Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")
SRC_DIR = Path(ticket_api.__file__).resolve().parents[1]
WRITE_INTENT = re.compile(
    r"\b(add|post|submit|send|leave|put|write)\b[^.?!]*\b(comment|note|update|reply)\b"
    r"|\b(add|post|submit|send)\s+(it|this|that)\b",
    re.IGNORECASE,
)


def _bounded(name: str, default: float, low: float, high: float) -> float:
    try:
        return min(max(float(os.getenv(name, default)), low), high)
    except ValueError:
        return default


@dataclass(frozen=True)
class AgentSettings:
    model: str
    base_url: str
    max_steps: int
    max_tool_calls: int
    run_timeout: float
    model_timeout: float
    tool_timeout: float

    @classmethod
    def from_env(cls) -> "AgentSettings":
        root = (os.getenv("AI_BASE_URL") or "https://api.groq.com").rstrip("/")
        return cls(
            model=os.getenv("AGENT_MODEL") or os.getenv("AI_MODEL") or "openai/gpt-oss-20b",
            base_url=f"{root}/openai/v1",
            max_steps=int(_bounded("AGENT_MAX_STEPS", 6, 1, 12)),
            max_tool_calls=int(_bounded("AGENT_MAX_TOOL_CALLS", 6, 1, 12)),
            run_timeout=_bounded("AGENT_TIMEOUT_SECONDS", 60, 5, 180),
            model_timeout=_bounded("AI_TIMEOUT_SECONDS", 20, 1, 120),
            tool_timeout=_bounded("AGENT_TOOL_TIMEOUT_SECONDS", 10, 1, 60),
        )


def build_client(settings: AgentSettings) -> AsyncOpenAI | None:
    """The model client, or None when GROQ_API_KEY is not set. The key is never logged."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return None
    return AsyncOpenAI(
        api_key=api_key, base_url=settings.base_url, timeout=settings.model_timeout, max_retries=1
    )


class ToolBudgetExceeded(AgentsException):
    def __init__(self) -> None:
        super().__init__("tool call limit reached")


class Budget(RunHooks):
    """Counts tool calls across the run and stops it when the limit is passed."""

    def __init__(self, limit: int) -> None:
        self.limit, self.calls, self.names = limit, 0, []

    async def on_tool_start(self, context, agent, tool) -> None:
        self.calls += 1
        self.names.append(getattr(tool, "name", "?"))
        if self.calls > self.limit:
            raise ToolBudgetExceeded()


@dataclass
class AgentReply:
    trace_id: str
    status: str  # answered | approval_required | limit_reached | failed
    answer: str
    pending: models.AgentAction | None = None
    error_kind: str | None = None
    tools_used: list[str] = field(default_factory=list)


LIMIT_ANSWER = (
    "I stopped because this request needed more steps than I am allowed ({what}). Nothing was "
    "changed. Please ask a more specific question, for example with the ticket number."
)
FAILED_ANSWERS = {
    "rate_limited": "The AI service is busy right now. Nothing was changed. Try again shortly.",
    "timeout": "The assistant took too long to answer. Nothing was changed. Try again.",
    "invalid_model_output": "The assistant produced an invalid tool request, so I stopped. "
    "Nothing was changed. Please rephrase your question.",
    "tools_unavailable": "The ticket tools are not available right now. Nothing was changed.",
}
DEFAULT_FAILED = "The AI assistant is not available right now. Nothing was changed."


def _mcp_env(db: Session, user: models.User, trace_id: str, source: str) -> dict[str, str]:
    """Least privilege: the tool server gets the database, a short-lived token for this user and
    the trace id. It does not get the model API key."""
    return {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(SRC_DIR),
        "DATABASE_URL": db.get_bind().url.render_as_string(hide_password=False),
        "JWT_SECRET": security.jwt_secret(),
        "TICKET_MCP_TOKEN": security.create_token(user.id),
        "TICKET_MCP_TRACE_ID": trace_id,
        "TICKET_MCP_SOURCE": source,
    }


def mcp_server(
    db: Session,
    user: models.User,
    trace_id: str,
    settings: AgentSettings,
    source: str = "agent",
    on_tool_failure: Callable | None = None,
):
    return MCPServerStdio(
        params={
            "command": sys.executable,
            "args": ["-m", "ticket_api.agent.mcp_server"],
            "env": _mcp_env(db, user, trace_id, source),
        },
        name="ticket-tools",
        cache_tools_list=True,
        client_session_timeout_seconds=settings.tool_timeout,
        require_approval={"always": {"tool_names": ["add_comment"]}},
        **({"failure_error_function": on_tool_failure} if on_tool_failure else {}),
    )


def _model_settings(model: str) -> ModelSettings:
    extra = {"reasoning": Reasoning(effort="low")} if model.startswith("openai/gpt-oss") else {}
    return ModelSettings(max_tokens=1200, parallel_tool_calls=False, **extra)


def _failure_kind(error: BaseException) -> str:
    if isinstance(error, openai.RateLimitError):
        return "rate_limited"
    if isinstance(error, openai.APITimeoutError | asyncio.TimeoutError | TimeoutError):
        return "timeout"
    if isinstance(error, openai.AuthenticationError | openai.PermissionDeniedError):
        return "auth"
    if isinstance(error, ModelBehaviorError | openai.BadRequestError):
        return "invalid_model_output"
    if isinstance(error, openai.APIError):
        return "unavailable"
    return "tools_unavailable"


async def ask(
    db: Session,
    user: models.User,
    message: str,
    history: list[dict[str, str]],
    client: AsyncOpenAI,
    settings: AgentSettings,
    now: Callable[[], datetime] = models.utc_now,
) -> AgentReply:
    trace_id = secrets.token_hex(16)
    started = time.perf_counter()
    budget = Budget(settings.max_tool_calls)

    def log(tool: str, status: str, approval: str, error: str | None, arguments=None) -> None:
        audit.record(
            db,
            trace_id=trace_id,
            user_id=user.id,
            source="agent",
            tool=tool,
            arguments=audit.redact(arguments) if arguments is not None else {},
            status=status,
            approval=approval,
            duration_ms=int((time.perf_counter() - started) * 1000),
            now=now(),
            error=error,
        )

    def tool_failure(context, error: Exception) -> str:
        """The SDK could not run a tool call (for example its arguments were not valid JSON, or
        the MCP call timed out). The tool did not run; the model gets a short, safe message."""
        name = getattr(context, "tool_name", None) or "unknown_tool"
        bad_input = isinstance(error, ModelBehaviorError)
        log(name, "invalid" if bad_input else "error", "not_required", type(error).__name__)
        if bad_input:
            return "Invalid arguments - the tool call was not valid JSON. The tool did not run."
        return "The tool failed. Nothing was changed."

    items = [{"role": m["role"], "content": m["content"]} for m in history]
    items.append({"role": "user", "content": message})
    try:
        async with mcp_server(db, user, trace_id, settings, on_tool_failure=tool_failure) as server:
            agent = Agent(
                name="Ticket Assistant",
                instructions=PROMPT,
                mcp_servers=[server],
                model=OpenAIChatCompletionsModel(model=settings.model, openai_client=client),
                model_settings=_model_settings(settings.model),
            )
            result = await asyncio.wait_for(
                Runner.run(agent, items, max_turns=settings.max_steps, hooks=budget),
                timeout=settings.run_timeout,
            )
    except (MaxTurnsExceeded, ToolBudgetExceeded) as exc:
        what = "steps" if isinstance(exc, MaxTurnsExceeded) else "tool calls"
        limit = settings.max_steps if what == "steps" else settings.max_tool_calls
        log("agent_run", "denied", "not_required", f"limit reached: {limit} {what}")
        return AgentReply(
            trace_id,
            "limit_reached",
            LIMIT_ANSWER.format(what=f"{limit} {what}"),
            error_kind=f"max_{what.replace(' ', '_')}",
            tools_used=budget.names,
        )
    except Exception as exc:  # model, network, MCP or SDK failure: logged, never shown raw
        kind = _failure_kind(exc)
        log("agent_run", "error", "not_required", f"{kind}: {type(exc).__name__}")
        return AgentReply(
            trace_id,
            "failed",
            FAILED_ANSWERS.get(kind, DEFAULT_FAILED),
            error_kind=kind,
            tools_used=budget.names,
        )

    if result.interruptions:
        return _pause_for_approval(db, user, message, result.interruptions, trace_id, log, now)
    answer = str(result.final_output or "").strip() or "I could not find an answer."
    log("agent_run", "ok", "not_required", None)
    return AgentReply(trace_id, "answered", answer, tools_used=budget.names)


def _pause_for_approval(db, user, message, interruptions, trace_id, log, now) -> AgentReply:
    """The model asked to call add_comment; the SDK paused before running it. Here the call
    becomes a pending approval, or is refused. Nothing is written in this function."""
    item = interruptions[0]
    raw = getattr(item.raw_item, "arguments", "{}")
    try:
        arguments = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except (TypeError, ValueError):
        arguments = None
    for extra in interruptions[1:]:
        log(extra.tool_name or "?", "denied", "missing", "only one write per request")

    def refuse(reason: str, answer: str) -> AgentReply:
        log(item.tool_name or "?", "denied", "missing", reason, arguments)
        return AgentReply(trace_id, "answered", answer, error_kind="write_refused")

    if item.tool_name != "add_comment" or not isinstance(arguments, dict):
        return refuse("unexpected write request", "I could not prepare that change.")
    if "approval_id" in arguments:
        return refuse(
            "model supplied an approval id",
            "I cannot approve changes myself. Nothing was written.",
        )
    if not WRITE_INTENT.search(message):
        return refuse(
            "the person's message did not ask for a comment",
            "I did not add or prepare any comment, because you did not ask for one. "
            "Nothing was written.",
        )
    try:
        args = AddCommentArgs.model_validate(arguments)
    except ValidationError:
        return refuse("invalid add_comment arguments", "I could not prepare a valid comment.")
    ticket = db.get(models.Ticket, args.ticket_id)
    if ticket is None or not security.can_access(user, ticket):
        return refuse(
            "ticket not found or not accessible",
            f"Ticket {args.ticket_id} was not found or you cannot access it. Nothing was written.",
        )
    action = approvals.propose(
        db, user=user, ticket_id=ticket.id, body=args.body, trace_id=trace_id, now=now()
    )
    log("add_comment", "paused", "requested", None, arguments)
    return AgentReply(
        trace_id,
        "approval_required",
        f"I prepared a comment for ticket #{ticket.id}. It has NOT been added. "
        "Review it below and choose Approve or Reject.",
        pending=action,
    )
