# Spec 003 – Ticket Assistant agent with MCP (Day 15, FS07)

Status: implemented on branch `001-agent-mcp-integration`; learner review pending.

## User stories
1. As an employee I ask "What is the status of my laptop ticket?" and get the answer from my own tickets.
2. As an employee I can ask to search, show or summarise my tickets, and to draft a comment.
3. As an employee I can ask the assistant to add a comment; it is written only after I approve the exact text.
4. As a support agent I can do the same for all tickets.
5. As a reviewer I can trace every tool call of a request.

## Requirements
- R1 MCP server (official Python SDK) with `search_tickets`, `get_ticket` (read-only) and `add_comment` (approval required).
- R2 Tools use the REST visibility rule; ids of inaccessible tickets cannot be probed.
- R3 Arguments validated; unknown arguments refused; no identity or permission arguments.
- R4 Approval enforced in code: human decision via authenticated REST only; single use; exact ticket and text; expiry.
- R5 Agent loop (OpenAI Agents SDK on Groq) with max steps, max tool calls, timeouts and safe failure answers.
- R6 Every tool call logged with trace id, redacted arguments, status, approval, write flag, duration, error.
- R7 Ticket text treated as untrusted data; injected instructions cannot cause a write.
- R8 UI: question, answer, tool activity, draft vs. proposal, Approve / Reject, errors.
- R9 Eight scenarios reproducible on synthetic data; at least 7/8; injection scenario writes nothing.

## Out of scope
Changing ticket status or priority through the agent; multi-step plans with several writes; streaming agent answers.

Details: `docs/agent-mcp.md`. Tests: `backend/tests/test_agent_*.py`, `test_mcp_server.py`, `frontend/src/pages/TicketAgent.test.tsx`,
`frontend/e2e/ticket-agent.spec.ts`. Scenario runner: `backend/agent_eval/`.
