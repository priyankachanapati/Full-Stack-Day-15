# AGENTS.md – ticket application

Support tickets with login, employee and agent roles, and SLA tracking. Details: `docs/architecture.md`.

## Map
- `backend/src/ticket_api/`: `main.py` routes, `security.py` login and permissions, `sla.py` SLA rules, `models.py`, `schemas.py`, `errors.py`
- `backend/src/ticket_service/`: status rules from Day 9; don't edit
- `backend/tests/`, `backend/migrations/`
- `frontend/src/`: `pages/`, `components/`, `hooks/`, `services/`, `types/`; `frontend/e2e/` Playwright
- `specs/`: specifications; `.specify/`: Spec Kit and the constitution

## Commands
- Backend (in `backend/`): `uv sync`, `uv run pytest`, `uv run ruff check .`
- Frontend (in `frontend/`): `npm ci`, `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`
- End to end (in `frontend/`): `npm run e2e` (starts its own API and database)

## Scoped rules
- Always: `.cursor/rules/project.mdc`
- `backend/**/*.py`: `.cursor/rules/backend.mdc`
- `frontend/**/*.tsx`: `.cursor/rules/frontend.mdc`

Cursor reads these files itself. OpenCode loads them through `opencode.json`, all three at once. Claude Code uses the copies in `.claude/rules/`.

## Working rules
1. Read the spec and tasks first; change only what the task needs.
2. Write the test, then the code; show test and lint results.
3. Ask before adding a dependency, a migration or a rule that is not in the spec.
