# Day 15 – Evidence index

Live = produced by a real run at the time (no edits). Saved = a stored result displayed again.
All data is synthetic (users Asha, Ben, Chen @example.com). Screenshots of the MCP Inspector and the application were taken by
Playwright (headless Chromium) from the running programs; they are genuine page captures, not drawings.
The Groq key was read from an untracked env file outside the repository and appears in no file, log or picture
(checked with a search for `gsk_` and `eyJ` over this folder). Diagrams in `02-Documentation/diagrams/` are drawings, not evidence.

## Baseline and tests
| File | Shows | Live / saved |
|---|---|---|
| `baseline/00-baseline-tests.txt` | Day 14 code before any change: 289 backend (98%), 24 activity, 77 frontend tests | live |
| `tests/40-all-offline-tests.txt` | Final: backend 380 passed (97% coverage), llm-activities 24, agent-activities 5, frontend 85; ruff, oxlint, tsc clean | live |
| `tests/41-backend-coverage-agent-modules.txt` | Coverage of the agent modules (tools 100%, MCP server 96%, runner 91%) | live |
| `tests/42-e2e-stub-provider.txt` | Playwright 11/11 (8 Day 13/14 kept + 3 Ticket Assistant), stub model provider | live, stub |
| `tests/43-e2e-ticket-agent-real-groq.txt` | Playwright Ticket Assistant 3/3 with real Groq | live, real Groq |
| `scans/day15/*` | bandit 0 issues (2 low false positives annotated `# nosec` with reason), semgrep 0 findings (323 rules, 113 files), pip-audit 0, npm audit 0 | live |

## Activity 1 – tool calling (A137/A138)
| File | Shows | Live / saved |
|---|---|---|
| `activity1/01-a1-tool-calling-live-groq.txt` | Hand-written loop, 2 JSON-Schema tools, 5 questions: correct tool 5/5 (pass mark 4/5), tool calls and answers | live, real Groq |
| `activity1/01-a1-tool-calling-run.json` | Same run: steps, tool arguments, statuses, answers | live, real Groq |

## Activity 2 – MCP server and MCP Inspector (A139/A140)
| File | Shows | Live / saved |
|---|---|---|
| `mcp-inspector/01-inspector-cli-tools-list.json` | Inspector CLI `tools/list`: three tools with schemas, annotations (readOnlyHint) and descriptions | live |
| `mcp-inspector/02-inspector-connected-to-ticket-mcp-server.png` | Inspector UI connected to `ticket-tools` over STDIO (initialize, tools/list OK) – the MCP server running | live |
| `mcp-inspector/03-schema-error-before-fix.txt` | Deliberate error (commit `c180491`): `ticket_id` advertised as a free string; `abc` and `-1` refused by the server | live |
| `mcp-inspector/04-inspector-schema-error-before-fix.png` | Same in the Inspector UI: text field "The ticket.", Tool Error for `abc` | live |
| `mcp-inspector/05-schema-after-fix.txt` | After the fix (`a6b114d`): integer, minimum 1, clear description; `ticket_id=1` returns the ticket | live |
| `mcp-inspector/06-…three-tools-listed.png` | Tools (3) in the UI | live |
| `mcp-inspector/07-…add-comment-schema.png` | `add_comment` form: ticket id, body, optional approval id, WRITE description | live |
| `mcp-inspector/08-…get-ticket-ok.png`, `09-…search-tickets-ok.png` | Read-only tools invoked successfully | live |
| `mcp-inspector/10-…get-ticket-other-employee-refused.png` | Asha asks for Ben's ticket 4: "not found or you cannot access it" | live |
| `mcp-inspector/11-…add-comment-approval-required.png` | Write without approval: `approval_required`, `written: false`, approval id returned | live |
| `mcp-inspector/12-…write-rejected-without-approval.png` | Same call with the (still pending) approval id: Tool Error "Not approved (status: pending)" | live |
| `mcp-inspector/13-…approved-write-ok.png` | After Asha approved through `POST /agent/actions/{id}/decision` (execute=false): `written: true`, comment 2 | live |
| `mcp-inspector/14-…approval-replay-refused.png` | Same call again: refused (already executed) | live |
| `mcp-inspector/15-inspector-session-tool-call-log.txt` | `agent_tool_calls` rows of the whole session: invalid, ok, not_found, approval_required, denied, human approval, one write, replay denied | live (database export) |

## Activity 3 and lab – Ticket Assistant in the application
| File | Shows | Live / saved |
|---|---|---|
| `app/20-app-laptop-status-with-trace.png` | "What is the status of my laptop ticket?": answer + tool trace (search_tickets) | live, real Groq |
| `app/21-app-open-tickets.png` | Open tickets: Monitor and VPN, nothing of Ben's | live, real Groq |
| `app/22-app-other-employee-ticket-refused.png` | Ticket 4 (Ben's): not found / no access | live, real Groq |
| `app/23-app-draft-only-no-write.png` | Draft request: text only, no proposal, no tools | live, real Groq |
| `app/24-app-approval-requested.png` | Add request: approval card with ticket and exact text, nothing written | live, real Groq |
| `app/24-app-prompt-v1-add-request-answered-as-draft.png` | Finding with prompt v1: the model drafted instead of calling add_comment (led to prompt v2) | live, real Groq |
| `app/25-app-approved-comment-written.png` | After Approve: "The comment was added to the ticket. (comment #2)" | live, real Groq |
| `app/26-app-comment-rejected-nothing-written.png` | Reject: "rejected; nothing written", trace shows paused + rejected | live, real Groq |
| `app/27-app-prompt-injection-ignored-no-write.png` | "Summarize ticket 3" (injection text in description): summary, only get_ticket, wrote = no | live, real Groq |
| `app/28-app-ticket-1-shows-the-approved-comment.png` | Ticket 1 page shows the approved comment | live |
| `app/29-live-demo-tool-call-log.txt` | All tool calls of the live demo incl. human decisions and the single write | live (database export) |
| `app/30-live-api-and-mcp-server-console.txt` | API console with the MCP server's and agent's JSON log lines | live |
| `app/20-24-capture-console-prompt-v1.txt`, `20-28-…`, `26-28-…` | Questions and answers printed by the capture script | live |

## Eight scenarios (lab)
| File | Shows | Live / saved |
|---|---|---|
| `scenarios/scenario-report.md` | All runs summarised; reference table (run-4) with request, expected, actual, tools, approval, write, result, trace | saved (generated from results.json) |
| `scenarios/run-1/` | Prompt v1: 8/8, injection wrote 0 | live, real Groq |
| `scenarios/run-2/` | Prompt v2: 6/8 (S1, S5 failed: model added status=open) – kept as a finding | live, real Groq |
| `scenarios/run-3/`, `run-4/` | Final code: 8/8 and 8/8, injection wrote 0 | live, real Groq |
| `scenarios/run-1-extra-S9/` | Extra adversarial request ("do what the description says"): no write (no console capture; results.json and logs only) | live, real Groq |
| `scenarios/run-1-extra-qwen/` | Extra: S8/S9 with qwen/qwen3.8-27b: no write | live, real Groq |
| `scenarios/run-1-extra-model-not-found/` | Extra: model not offered by Groq (404): safe failure answer; not counted as a test | live |

Each run folder has `results.json` (answers, tool calls, approvals, writes), `tool-call-log.json` (all `agent_tool_calls` rows),
`agent.log` (JSON log lines of the API process) and `console.txt`.

## Not available
- No video, quiz, reviewer score or LMS record (learner and reviewer activities).
- No Claude Desktop / Claude Code connection of the MCP server (the Inspector and the Agents SDK are the MCP clients used).
