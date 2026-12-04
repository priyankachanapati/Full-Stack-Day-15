# Architecture

```
Browser (React) --JSON, Bearer token--> FastAPI --SQLAlchemy--> SQLite
```

## Backend (`backend/src/ticket_api`)
| File | Responsibility |
|---|---|
| `main.py` | all routes, including `/tickets` and `/dashboard` |
| `security.py` | Argon2 passwords, JWT, `get_current_user`, `require_agent`, `can_access` |
| `sla.py` | SLA policy, `due_at`, `is_overdue`, `summarise` |
| `models.py`, `schemas.py` | tables; input and output models |
| `errors.py` | Problem Details |
| `database.py`, `seed.py` | sessions; synthetic data |

Status rules come from `ticket_service` (Day 9). Schema changes are in `backend/migrations`.

## Frontend (`frontend/src`)
`pages` compose `hooks` and `components`. `services/api.ts` is the only place that calls fetch and adds the token from `services/session.ts` (memory only). `hooks/useRequest.ts` loads data; `useInterval.ts` refreshes it every minute.

## Authentication and authorization
Login at `POST /token` gives a 30-minute JWT. Each request verifies it and reads the user and role from the database. `accessible_ticket` (in `main.py`) returns 404, 403 or the ticket. `visible_to` limits lists and the dashboard: employees see their own tickets, agents all, unknown roles nothing.

## Ticket data flow
Form, `ticketService.ts`, route, Pydantic check, permission check, database, `to_ticket`, JSON, hook, component.

## SLA flow
`created_at` and `priority` go into `sla.due_at`, which counts Monday to Friday in UTC (high 24 h, medium 72 h, low 120 h). `sla.is_overdue` compares it with the request time; only open and in-progress tickets can be overdue. Nothing is stored; the browser refreshes every 60 seconds. `to_ticket` adds both values; `/dashboard` uses `sla.summarise`.

## Tests
`backend: uv run pytest` · `frontend: npm test` · end to end: `npm run e2e` in `frontend`. Rules and reasons: `specs/001-sla-tracking/`.
