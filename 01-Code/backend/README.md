# Backend: ticket API with login, roles, SLA tracking (Days 10, 12, 13) and AI triage (Day 14)

    uv sync
    uv run alembic upgrade head        # creates ticket_api.db
    SEED_PASSWORD=... PYTHONPATH=src uv run python -m ticket_api.seed   # synthetic data, only into an empty database
    uv run uvicorn ticket_api.main:app --app-dir src --port 8010

Required: `JWT_SECRET` (at least 32 characters). Docs at /docs only with `ENABLE_DOCS=1`. Settings: `ACCESS_TOKEN_MINUTES` (30), `DATABASE_URL` (default `sqlite:///./ticket_api.db`), `CORS_ORIGINS` (comma-separated, default none).

    uv run pytest --cov=ticket_api --cov-report=term-missing
    uv run ruff check .

The agreed contract is `docs/openapi-spec.json`; `docs/openapi.json` is exported from the running code.
`src/ticket_service` is copied unchanged from Full-Stack-Day-09 commit 4f456fb (`docs/day09-ticket_service-4f456fb.sha256`).
Sign in at `/token`; everyone registers as an employee. Agents are created by the seed script or in the database.

Day 14 (AI): `src/ticket_api/ai/`. Settings: `GROQ_API_KEY` (no key = manual triage only), `AI_MODEL` (default
`openai/gpt-oss-20b`), `AI_TIMEOUT_SECONDS` (20), `AI_MAX_RETRIES` (2), optional `AI_BASE_URL`, `AI_LOG_FILE`.
Routes: `POST /tickets/{id}/triage`, `POST /tickets/{id}/triage/decision`, `GET /triage-log` (agents), `POST /chat`
(signed-in users, NDJSON stream). Evaluation: `eval/README.md`.
