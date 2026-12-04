#!/bin/bash
# Runs every offline check (no API key, no network calls to a model provider). E2E: cd frontend && npm run e2e
set -u
cd "$(dirname "$0")"
step() { echo; echo "== $1"; }
step "backend: ruff + pytest with coverage"
(cd backend && uv run -q ruff check . && uv run -q pytest -q -p no:warnings --cov=ticket_api --cov-report=term 2>&1 | grep -E "TOTAL|passed|failed")
step "llm-activities: ruff + pytest"
(cd llm-activities && uv run -q ruff check . && uv run -q pytest -q 2>&1 | tail -1)
step "agent-activities (Day 15 Activity 1): ruff + pytest"
(cd agent-activities && uv run -q ruff check . && uv run -q pytest -q 2>&1 | tail -1)
step "frontend: lint, typecheck, vitest"
# Day 15: a lint failure used to stop this step without any output; now it is printed.
(cd frontend && { if npm run -s lint >/dev/null 2>&1; then echo "oxlint: no warnings"; else echo "oxlint: FAILED"; npm run -s lint 2>&1 | tail -5; fi; }
 npm run -s typecheck && echo "tsc: no errors"; npx vitest run 2>&1 | grep -E "Test Files|Tests ")
