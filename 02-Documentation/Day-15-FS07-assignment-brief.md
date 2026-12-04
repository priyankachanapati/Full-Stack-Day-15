# Day 15 – FS07 Agents, Tools & MCP Integration – Assignment Brief

Source: `References/curriculum-fullstack-days-09-20.md` rows A136–A144 (official text wins) and the learner's Day 15 request (2026-12-03).
Status: Completed – Pending Review. Nothing is submitted.

## Learning objectives (A136)
- Implement tool calling in an app.
- Build a simple MCP server.
- Integrate an agent with safe permissions.
- Day pass: lab rubric average >= 3.5 with no criterion below 3; quiz >= 80%.

## Activities
| Row | Activity | Check (official) |
|---|---|---|
| A137 | Draw the tool-calling loop for a "get order status" tool | expose 2 tools (search tickets, get ticket) to a model and handle tool results; model calls the correct tool for 4/5 test questions |
| A138 | Implement a tool and complete the full tool loop (JSON schema, tool_use/tool_result) in Python | same as A137 |
| A139 | Build an MCP server with one tool and connect it to a client | MCP server exposing read-only ticket search; tool listed and callable from a client |
| A140 | Test the server's tools with MCP Inspector and fix one schema error | same as A139 |
| A141 | Build a 2-tool agent and call it from a FastAPI endpoint (OpenAI Agents SDK) | agent drafts responses using tools; write actions require approval; approval enforced in code, not only prompt |
| A142 | List how the 2-tool agent would change on the Claude Agent SDK | same as A141 |
| A143 | **Lab: Ticket Assistant Agent with MCP** | rubric 1–5: tool design; correctness on 8 scenarios (>= 7); approval enforced; injection resisted; logging/traceability. Pass: average >= 3.5; injection scenario does not trigger a write |
| A144 | Knowledge check, 4 questions | >= 80% (learner, LMS) |

Lab instructions (A143): 1) MCP server: `search_tickets`, `get_ticket` (read-only), `add_comment` (requires approval);
2) agent loop with max steps and logging of each tool call; 3) test 8 scenarios incl. prompt-injection text inside a ticket
description; 4) document permissions. Evidence: MCP server code, agent code, scenario test log, permission table.
Required tools: MCP SDK (Python or TS), chosen agent SDK, your ticket API.

## Decisions
- Provider: Groq (learner's standing decision since Day 14; only key available). No OpenAI or Anthropic call is made.
- Agent SDK: OpenAI Agents SDK 0.26.2 on Groq's OpenAI-compatible chat completions; SDK tracing disabled (it uploads to OpenAI).
- Claude Agent SDK: needs Claude models (Anthropic API), so it is compared in writing (A142), not run.
- MCP SDK: official Python SDK `mcp` 2.3.0 (fits the FastAPI backend). MCP Inspector 2.17.0 (UI and CLI) as the test client.
- Code base: Day 14 `Full-Stack-Day-14` commit `79c7c7c`, copied unchanged with a SHA-256 manifest; Day 14 repository not modified.
- Cursor/OpenCode: not named by the FS07 activities, not used.

## Learner-only items
Videos (A137–A142), knowledge check (A144), reading and accepting the document, demo/Q&A, reviewer scoring and LMS submission.
