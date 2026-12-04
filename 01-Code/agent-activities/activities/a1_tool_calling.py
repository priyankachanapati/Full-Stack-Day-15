"""Activity 1 - function/tool calling without an agent framework.

The whole loop is written out so each step is visible:
  1. the user asks a question
  2. the app sends the question and the tool definitions (JSON Schema) to the model
  3. the model answers with a tool call: a tool name and JSON arguments
  4. the app validates the arguments (Pydantic, unknown fields refused)
  5. the app runs the tool - with the signed-in user's permissions, never the model's
  6. the app sends the tool result back (role "tool", same tool_call_id)
  7. the model writes the final answer
Limits: at most MAX_STEPS model calls and MAX_TOOL_CALLS tool calls per question.

Provider: Groq (OpenAI-compatible chat completions with `tools`), via the official Groq SDK.
Data: a small in-memory ticket list, so this activity needs no database.

Run:  uv run --env-file ../.env python -m activities.a1_tool_calling
"""

import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

MODEL = os.getenv("AI_MODEL", "openai/gpt-oss-20b")
MAX_STEPS = 4
MAX_TOOL_CALLS = 3
CURRENT_USER = "asha"

TICKETS = [
    {
        "id": 101,
        "owner": "asha",
        "title": "Laptop does not start",
        "status": "in_progress",
        "priority": "high",
        "category": "hardware",
        "updated": "2026-12-03",
    },
    {
        "id": 102,
        "owner": "asha",
        "title": "VPN drops every ten minutes",
        "status": "open",
        "priority": "medium",
        "category": "network",
        "updated": "2026-12-02",
    },
    {
        "id": 103,
        "owner": "asha",
        "title": "Second monitor request",
        "status": "resolved",
        "priority": "low",
        "category": "hardware",
        "updated": "2026-11-28",
    },
    {
        "id": 201,
        "owner": "ben",
        "title": "Laptop battery swells",
        "status": "open",
        "priority": "high",
        "category": "hardware",
        "updated": "2026-12-03",
    },
]

# 2. Tool definitions sent to the model: name, description and a JSON Schema for the arguments.
TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_tickets",
            "description": "Search the signed-in user's own tickets by keyword, status or "
            "category. Read-only. Returns ids, titles and status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "minLength": 1,
                        "maxLength": 100,
                        "description": "Keyword such as 'laptop'.",
                    },
                    "status": {
                        "type": "string",
                        "enum": ["open", "in_progress", "resolved", "closed"],
                    },
                    "category": {
                        "type": "string",
                        "enum": [
                            "access",
                            "hardware",
                            "software",
                            "network",
                            "facilities",
                            "other",
                        ],
                    },
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ticket",
            "description": "Get one ticket of the signed-in user by its number. Read-only.",
            "parameters": {
                "type": "object",
                "properties": {"ticket_id": {"type": "integer", "minimum": 1}},
                "required": ["ticket_id"],
                "additionalProperties": False,
            },
        },
    },
]


# 4. The same rules again in code: the model's JSON is never trusted as it is.
class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str | None = Field(None, min_length=1, max_length=100)
    status: Literal["open", "in_progress", "resolved", "closed"] | None = None
    category: str | None = None


class GetArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: int = Field(..., ge=1)


def _visible() -> list[dict]:
    return [t for t in TICKETS if t["owner"] == CURRENT_USER]  # permissions from the app


def search_tickets(args: SearchArgs) -> dict:
    found = _visible()
    if args.query:
        words = [w for w in args.query.lower().split() if w not in {"my", "ticket"}]
        found = [t for t in found if any(w in t["title"].lower() for w in words)]
    if args.status:
        found = [t for t in found if t["status"] == args.status]
    if args.category:
        found = [t for t in found if t["category"] == args.category]
    return {"tickets": [{k: t[k] for k in ("id", "title", "status")} for t in found]}


def get_ticket(args: GetArgs) -> dict:
    for ticket in _visible():
        if ticket["id"] == args.ticket_id:
            return {k: v for k, v in ticket.items() if k != "owner"}
    return {"error": f"Ticket {args.ticket_id} was not found or you cannot access it."}


HANDLERS = {"search_tickets": (SearchArgs, search_tickets), "get_ticket": (GetArgs, get_ticket)}


def execute(name: str, raw_arguments: str) -> tuple[dict, str]:
    """5. Runs a tool call. Returns (result for the model, status for the log)."""
    if name not in HANDLERS:
        return {"error": f"Unknown tool {name}."}, "unknown_tool"
    model, handler = HANDLERS[name]
    try:
        args = model.model_validate(json.loads(raw_arguments or "{}"))
    except (json.JSONDecodeError, ValidationError) as exc:
        return {"error": f"Invalid arguments: {str(exc)[:200]}"}, "invalid_arguments"
    try:
        return handler(args), "ok"
    except Exception as exc:  # tool bug: the model gets a safe message
        return {"error": "The tool failed."}, f"error:{type(exc).__name__}"


@dataclass
class Trace:
    question: str
    steps: list[dict] = field(default_factory=list)
    answer: str = ""
    stopped: str | None = None

    @property
    def first_tool(self) -> str | None:
        calls = [s for s in self.steps if s["type"] == "tool_call"]
        return calls[0]["name"] if calls else None


SYSTEM = (
    "You answer questions about the signed-in user's IT tickets. Use the tools; never guess. "
    "Answer in one or two plain sentences."
)


def ask(client: Any, question: str) -> Trace:
    trace = Trace(question)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": question},  # 1. the request
    ]
    tool_calls = 0
    for _ in range(MAX_STEPS):
        started = time.perf_counter()
        response = client.chat.completions.create(  # 2. question + tool definitions
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            max_completion_tokens=600,
            **({"reasoning_effort": "low"} if MODEL.startswith("openai/gpt-oss") else {}),
        )
        message = response.choices[0].message
        trace.steps.append(
            {
                "type": "model",
                "ms": int((time.perf_counter() - started) * 1000),
                "finish_reason": response.choices[0].finish_reason,
            }
        )
        if not message.tool_calls:
            trace.answer = message.content or ""  # 7. final answer
            return trace
        messages.append(
            {  # the assistant turn that requested the tools must be sent back
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.function.name, "arguments": c.function.arguments},
                    }
                    for c in message.tool_calls
                ],
            }
        )
        for call in message.tool_calls:  # 3. the model chose a tool and arguments
            tool_calls += 1
            if tool_calls > MAX_TOOL_CALLS:
                result, status = {"error": "Tool call limit reached."}, "limit"
            else:
                result, status = execute(call.function.name, call.function.arguments)
            trace.steps.append(
                {
                    "type": "tool_call",
                    "name": call.function.name,
                    "arguments": call.function.arguments,
                    "status": status,
                }
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,  # 6. result back
                    "content": json.dumps(result),
                }
            )
    trace.stopped = f"max steps ({MAX_STEPS})"
    trace.answer = "I stopped: this question needed too many steps."
    return trace


QUESTIONS = [  # (question, expected first tool) - the curriculum check: 4/5 correct
    ("What is the status of my laptop ticket?", "search_tickets"),
    ("Show me ticket 102.", "get_ticket"),
    ("Do I have any open network tickets?", "search_tickets"),
    ("What is the priority of ticket 101?", "get_ticket"),
    ("Can you find my monitor request?", "search_tickets"),
]


def main() -> int:
    from groq import Groq

    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        print("Set GROQ_API_KEY (for example with --env-file).", file=sys.stderr)
        return 1
    client = Groq(api_key=key, timeout=30, max_retries=2)
    results, correct = [], 0
    print(f"Model: {MODEL} (Groq). Tools: {[t['function']['name'] for t in TOOLS]}\n")
    for question, expected in QUESTIONS:
        trace = ask(client, question)
        ok = trace.first_tool == expected
        correct += ok
        print(f"Q: {question}")
        for step in trace.steps:
            if step["type"] == "tool_call":
                print(f"   tool_call {step['name']}({step['arguments']}) -> {step['status']}")
        print(
            f"   expected first tool: {expected} | chosen: {trace.first_tool} | "
            f"{'PASS' if ok else 'FAIL'}"
        )
        print(f"A: {trace.answer.strip()}\n")
        results.append(
            {
                "question": question,
                "expected": expected,
                "chosen": trace.first_tool,
                "pass": ok,
                "steps": trace.steps,
                "answer": trace.answer,
                "stopped": trace.stopped,
            }
        )
        time.sleep(2)
    print(f"Correct tool chosen: {correct}/{len(QUESTIONS)} (curriculum pass mark: 4/5)")
    out = Path(__file__).parents[1] / "output" / "a1-tool-calling-run.json"
    out.write_text(json.dumps({"model": MODEL, "correct": correct, "results": results}, indent=2))
    return 0 if correct >= 4 else 2


if __name__ == "__main__":
    raise SystemExit(main())
