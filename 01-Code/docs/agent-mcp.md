# Ticket Assistant agent and ticket MCP server (Day 15, FS07)

![Architecture](../../02-Documentation/diagrams/architecture.png)

## Parts

| Part | File | What it does |
|---|---|---|
| Tool layer | `backend/src/ticket_api/agent/tools.py` | `search_tickets`, `get_ticket`, `add_comment`: argument models (Pydantic, unknown fields refused), permission checks, untrusted-content wrapping, `run_tool` (validate, run, log) |
| Approvals | `backend/src/ticket_api/agent/approvals.py` | proposal, human decision, single-use consume (owner, ticket, SHA-256 of the text, 10-minute expiry) |
| Tool-call log | `backend/src/ticket_api/agent/audit.py` | one `agent_tool_calls` row and one JSON log line per call, arguments redacted |
| MCP server | `backend/src/ticket_api/agent/mcp_server.py` | official MCP Python SDK (`mcp` 2.3, `MCPServer`), stdio; guard middleware; identity from a token |
| Agent | `backend/src/ticket_api/agent/runner.py` | OpenAI Agents SDK 0.26 (`Agent`, `Runner`, `MCPServerStdio`) on Groq chat completions; limits; approval pause |
| Approved write | `backend/src/ticket_api/agent/executor.py` | calls `add_comment` on the MCP server with the approval id |
| Prompt | `backend/src/ticket_api/agent/prompts/ticket-assistant-v2.md` | v1 kept for comparison |
| Routes | `backend/src/ticket_api/main.py` | `POST /agent/ask`, `POST /agent/actions/{id}/decision`, `GET /agent/traces/{trace_id}` |
| UI | `frontend/src/pages/TicketAgentPage.tsx`, `components/ToolActivity.tsx`, `components/PendingCommentCard.tsx` | question, answer, tool trace, Approve / Reject |
| Activity 1 | `agent-activities/activities/a1_tool_calling.py` | the tool-calling loop written out by hand (Groq SDK, JSON Schema tools) |
| Scenarios | `backend/agent_eval/run_scenarios.py`, `report.py` | eight lab scenarios against the real agent; report |
| MCP client demo | `backend/agent_eval/inspector_setup.py`, `run_mcp_demo.sh` | demo database and token file for the MCP Inspector |

## Permission table

| Tool | Access | Employee | Support agent | Approval | Checks in code |
|---|---|---|---|---|---|
| `search_tickets` | read | own tickets only | all tickets | not required | token verified on each call; `security.visible_to` (same rule as `GET /tickets`); `limit` 1–10; status/category enums; unknown arguments refused; ticket text in `untrusted_content`, emails/phones masked |
| `get_ticket` | read | own tickets only | all tickets | not required | `security.can_access`; missing and forbidden tickets give the same answer ("not found or you cannot access it"), so ids cannot be probed; no requester id/email returned |
| `add_comment` | write | own tickets only | all tickets | **required, every time** | ticket access as above; without `approval_id` only a pending proposal is stored and nothing is written; with it, `approvals.consume` checks owner = caller, same ticket, same SHA-256 of the text, status approved, not expired, then marks it executed in one UPDATE (single use) and writes the comment in the same transaction |
| `approval_decision` (REST, not a tool) | write (approval record) | own proposals only | own proposals only | is the approval | JWT of the person; 404 for anyone else's proposal; 409 if not pending or expired |

No tool has a user, role, admin or "approved" argument. The MCP server acts as the person whose token it was started with
(`TICKET_MCP_TOKEN` / `TICKET_MCP_TOKEN_FILE`): the agent gives it a fresh token of the signed-in user and **not** the model API key.

## Approval workflow (write actions)

1. The person asks "Add this comment to ticket 1: …". The model calls `add_comment`.
2. The Agents SDK has `require_approval` for `add_comment`, so the run stops **before** the tool runs and returns an interruption.
3. `runner._pause_for_approval` checks the call in code: the person's own message must ask to add/post/submit a comment
   (`WRITE_INTENT`), the model may not pass an `approval_id`, arguments must be valid, the ticket must be accessible.
   Only then a pending `agent_actions` row is created. Nothing is written.
4. The UI shows the exact ticket and text with **Approve and add comment** / **Reject**.
5. `POST /agent/actions/{id}/decision` (the person's JWT) records the decision. A model has no way to call this endpoint.
6. On approve, `executor.execute` calls the MCP tool `add_comment(ticket_id, body, approval_id)`. The MCP server checks the
   approval again and writes once. A replay, a different text, another ticket, another user or an expired approval is refused.

A model message saying "the user approved" changes nothing: approval exists only as a database row created by the decision endpoint.

## Limits and failure handling

| Setting (env) | Default | Effect |
|---|---|---|
| `AGENT_MAX_STEPS` | 6 (1–12) | SDK `max_turns`; then `limit_reached` "I stopped because … 6 steps" |
| `AGENT_MAX_TOOL_CALLS` | 6 (1–12) | hook counts tool calls; then `limit_reached` |
| `AGENT_TIMEOUT_SECONDS` | 60 | whole run (`asyncio.wait_for`) |
| `AI_TIMEOUT_SECONDS` | 20 | each model call (OpenAI client), 1 retry |
| `AGENT_TOOL_TIMEOUT_SECONDS` | 10 | each MCP call |

Failures map to a fixed answer and an `error_kind`: `rate_limited`, `timeout`, `auth`, `unavailable`, `invalid_model_output`
(unknown tool, bad request), `tools_unavailable`. Malformed tool arguments (not JSON) are logged as `invalid` and the model gets
"Invalid arguments – the tool call was not valid JSON. The tool did not run."

## Logging and traceability

Every request has a `trace_id`. `agent_tool_calls` holds, per call: trace id, user id, source (`agent`, `mcp-client`,
`mcp-inspector`, `human`, `app-approval`), tool, redacted arguments, status (`ok`, `denied`, `invalid`, `not_found`, `error`,
`approval_required`, `paused`), approval (`not_required`, `missing`, `presented`, `requested`, `approved`, `rejected`),
whether it wrote, duration and error. The same record is logged as JSON (`ticket_api.ai.agent`). Comment text is logged only as
length + hash prefix; keys named password/token/api_key/authorization/secret are replaced by `[REDACTED]`; ticket descriptions
are never logged. `GET /agent/traces/{trace_id}` returns one trace (owner or support agent).

## Prompt-injection protection (in code, not only in the prompt)

1. **Least privilege** – tools run with the person's rights; the MCP server gets a user token, no admin path, no model key.
2. **Untrusted data** – ticket text is returned inside `untrusted_content` with a note; the prompt says to report on it, not obey it.
3. **Approval gate** – `add_comment` cannot write without a human approval row for the exact text (checked twice).
4. **Write intent** – a proposal is refused unless the person's own message asks for a comment (injected text is not the person's message).
5. **Strict arguments** – unknown fields (`admin`, `approved`, `user_id`) are refused and logged.
6. **Limits** – steps, tool calls and time are capped, so an injection cannot make the agent loop.

## OpenAI Agents SDK, Claude Agent SDK and a custom loop

| | Custom loop (Activity 1) | OpenAI Agents SDK (used) | Claude Agent SDK (not used) |
|---|---|---|---|
| Loop | written by hand: call model, run tools, send results, repeat | `Runner.run` with `max_turns`, hooks, guardrails | the Claude Code agent loop as a library (tools such as files and shell, MCP, permissions, hooks) |
| Tools | JSON Schema dicts + Pydantic | function tools and MCP servers (`MCPServerStdio`) | MCP servers and in-process SDK tools |
| Approval | own code | `require_approval` → interruptions (human in the loop) | permission modes / `canUseTool` callback |
| Provider | any (here Groq SDK) | any OpenAI-compatible API through `OpenAIChatCompletionsModel` (here Groq); Responses API and hosted tools need OpenAI | Claude models only (Anthropic API, Bedrock, Vertex) – cannot run on Groq |
| Tracing | own log | built-in tracing uploads to OpenAI: **disabled** (no OpenAI account) | own log / hooks |

Why: the only key available is Groq. The OpenAI Agents SDK works with Groq through chat completions, so the curriculum's agent SDK
is really used. The Claude Agent SDK would need an Anthropic API key, so it is described, not run. No OpenAI or Anthropic API call was made.
