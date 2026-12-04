# Frontend: React ticket application (Days 11 to 13)
1. Start the backend: see the README in the repository root.
2. `cp .env.example .env && npm ci && npm run dev`, then open http://localhost:5173

Checks: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`, `npm run e2e` (once `npx playwright install chromium`).
Contract: `docs/ticket-api-openapi.json`. Sign-in is required; the token stays in memory, so a page reload signs out. The API enforces all permissions.
