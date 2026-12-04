# Spec 002 – AI triage and streaming assistant (Day 14, FS06)

Status: implemented and verified with real Groq on 2026-12-02 (evaluation run-1: 18/20 category accuracy, 20/20 valid outputs); merged by learner decision; learner review of labels pending.
Process note (constitution I): this spec was written during implementation, after the backend code, not before it.
Day 14 is not a Spec Kit day; the curriculum (A132–A134) and `02-Documentation/Day-14-FS06-assignment-brief.md` were the source.

## Requirements
| ID | Requirement | Test / evidence |
|---|---|---|
| FR-01 | Tickets have a category from a fixed set (`access, hardware, software, network, facilities, other`), default `other`, editable | `test_ai_routes.py::test_tickets_have_a_category...`, migration test |
| FR-02 | An agent can request an AI suggestion (category, priority, reply, reason, confidence) for a ticket; the ticket does not change | `test_triage_returns_a_validated_suggestion_and_changes_nothing` |
| FR-03 | Model output is requested with a strict JSON Schema and validated with Pydantic; invalid output is retried once, then manual triage | `test_ai_triage.py` (parse, retry, fallback) |
| FR-04 | Timeouts, 429s and outages are retried at most `AI_MAX_RETRIES` times with backoff (Retry-After honoured, capped at 10 s); permanent errors are not retried | `test_ai_triage.py`, `test_ai_provider.py` |
| FR-05 | If no valid suggestion is possible the API answers `status: unavailable` with a manual-triage message and no suggestion | `test_provider_problems_give_a_manual_triage_answer_not_an_error` |
| FR-06 | Email addresses and phone numbers are masked before any text reaches the provider | `test_ai_pii.py`, `test_only_masked_text_reaches_the_provider`, chat test |
| FR-07 | The agent accepts, edits or rejects; only the agent's save changes the ticket; the reply becomes a comment | decision tests in `test_ai_routes.py`, Playwright |
| FR-08 | Each request and decision is logged: request id, provider, model, prompt version, tokens, latency, attempts, outcome, decision; no ticket text, no PII, no key | `test_triage_is_logged_without_ticket_text`, log-line test |
| FR-09 | Only agents can triage, save decisions or read the triage log; employees get 403 and nothing reaches the provider | `test_authorization.py` matrix |
| FR-10 | `POST /chat` streams the answer as NDJSON events (`delta`, `done`, `error`) for signed-in users; 503 when not configured or down, 429 with Retry-After when rate-limited | chat tests in `test_ai_routes.py` |
| FR-11 | A client disconnect stops the stream and closes the upstream request | `test_client_disconnect_stops_the_stream_and_closes_the_provider` |
| FR-12 | React: Assistant page with streaming display, loading, error, retry, stop, clear; no duplicate sends | `Assistant.test.tsx` |
| FR-13 | React: triage panel on the ticket page for agents with accept/edit/reject and manual fallback | `Triage.test.tsx`, Playwright |
| NFR-01 | Prompt files are versioned in `backend/src/ticket_api/ai/prompts/`; the version is logged with every request | prompt files, log; `chat-v2` replaced `chat-v1` (raw Markdown in the UI) without editing v1 |
| NFR-02 | Evaluation on 20 synthetic tickets: >= 95% valid structured outputs, >= 80% category accuracy, tokens and latency per request | `backend/eval/` |

## Out of scope
Automatic triage without a human, AI on ticket creation, rate limiting per user, storing chat history on the server.
