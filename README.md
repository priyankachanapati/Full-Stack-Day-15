# Full-Stack-Day-15 – FS07 Agents, Tools & MCP Integration: Ticket Assistant agent with MCP

A Ticket Assistant agent for the ticket application: it answers questions such as "What is the status of my laptop ticket?"
with tools served by an MCP server, and adds a comment only after the person approves the exact text.

Built on Full-Stack-Day-14 (commit `79c7c7c`, copied unchanged; manifest `02-Documentation/reused-code-day14-79c7c7c.sha256`).
All Day 14 features (login, employee/agent roles, tickets, SLA dashboard, AI triage, chat) and tests are kept.

**Provider and SDKs:** Groq (`openai/gpt-oss-20b`) is the only model provider. The agent runs on the **OpenAI Agents SDK 0.26**
through Groq's OpenAI-compatible chat completions (SDK tracing disabled). No OpenAI or Anthropic API call is made; the Claude Agent
SDK is compared in writing only (it needs Claude models). MCP: official Python SDK `mcp` 2.3; tested with MCP Inspector 2.17.

| Part | Where |
|---|---|
| Activity 1: tool-calling loop by hand (Groq SDK, JSON Schema) | `01-Code/agent-activities/` |
| Tools, approvals, tool-call log | `01-Code/backend/src/ticket_api/agent/tools.py`, `approvals.py`, `audit.py` |
| MCP server | `01-Code/backend/src/ticket_api/agent/mcp_server.py` |
| Agent (Agents SDK, limits, approval pause) | `01-Code/backend/src/ticket_api/agent/runner.py`, `executor.py`, `prompts/` |
| REST routes | `POST /agent/ask`, `POST /agent/actions/{id}/decision`, `GET /agent/traces/{trace_id}` in `main.py` |
| UI | `01-Code/frontend/src/pages/TicketAgentPage.tsx` (nav: "Ticket agent") |
| Permission table, approval flow, logging, SDK comparison | `01-Code/docs/agent-mcp.md` |
| Scenario runner and report | `01-Code/backend/agent_eval/`, `03-Evidence/scenarios/scenario-report.md` |
| Spec | `01-Code/specs/003-ticket-agent-mcp/spec.md` |
| Brief, AI usage log, documentation, diagrams | `02-Documentation/` |
| Evidence | `03-Evidence/` (index: `evidence-index.md`) |

## Results
- Activity 1 (real Groq): correct tool for 5/5 questions (pass mark 4/5).
- Eight lab scenarios (real Groq, final code): run-3 8/8, run-4 8/8; the prompt-injection scenario wrote nothing in every run.
  Earlier runs are kept: run-1 8/8 (prompt v1), run-2 6/8 (finding fixed).
- MCP Inspector: three tools listed and called; a deliberate schema error found and fixed; write refused without approval,
  allowed once after approval, replay refused.
- Tests: backend 380 (97% coverage), activities 24 + 5, frontend 85, Playwright 11 (stub) and 3 (real Groq). Scans: 0 findings.

## Setup
Requirements: Python 3.12+ with `uv`, Node 22+. Keep `GROQ_API_KEY` in an env file that is never committed.

    cd 01-Code/backend && uv sync && uv run alembic upgrade head
    SEED_PASSWORD='choose-12-or-more' PYTHONPATH=src uv run python -m ticket_api.seed
    JWT_SECRET=<32+ chars> CORS_ORIGINS=http://localhost:5173 uv run --env-file <env file> uvicorn ticket_api.main:app --app-dir src --port 8010
    cd 01-Code/frontend && cp .env.example .env && npm ci && npm run dev

Without `GROQ_API_KEY` the Ticket Assistant answers 503 and everything else works.

## Run the checks

    01-Code/run-tests.sh                        # all offline tests (no model calls)
    cd 01-Code/frontend && npm run e2e          # Playwright with a local stub provider
    cd 01-Code/backend && uv run --env-file <env file> python agent_eval/run_scenarios.py --run run-N   # 8 scenarios, real Groq
    cd 01-Code/agent-activities && uv run --env-file <env file> python -m activities.a1_tool_calling    # Activity 1, real Groq
    cd 01-Code/backend && uv run python agent_eval/inspector_setup.py && npx @modelcontextprotocol/inspector agent_eval/run_mcp_demo.sh

Document (private Google Doc): https://docs.google.com/document/d/1qOqYZXNsThYAuboTZwDp09vxi0Q1AgfeFF1X_udW0Fw/edit – its file links point to branch `001-agent-mcp-integration`.
