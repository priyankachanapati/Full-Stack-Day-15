# AGENTS.md – ticket-frontend

React 19 + Vite + TypeScript frontend for the ticket API in `../backend`. Project rules: `../AGENTS.md`. SLA rules stay in the backend. The contract is `docs/ticket-api-openapi.json`; never call an endpoint that is not in it.

## Commands
`npm run lint`, `npm run typecheck`, `npm run test`, `npm run build`. Run all four and show the results before calling a step done.

## Structure (one responsibility per folder)
- `src/types/` API types. `src/services/` all network code: `api.ts` (one fetch wrapper, error mapping), `ticketService.ts` (one function per endpoint).
- `src/hooks/` data loading and state. `src/components/` presentational and form components. `src/pages/` compose hooks and components.
- Components and pages never call fetch. Services never import React.

## TypeScript and components
- Strict types, no `any`, no non-null `!`, no unexplained casts. `import type` for types. String unions instead of enums.
- Function components with named exports, PascalCase files, props in an interface named `<Component>Props`. Hooks start with `use`.
- Keep a component under about 120 lines; split by responsibility. Reuse StatusBadge, LoadingState, ErrorState and form field components instead of copying markup.
- Stable keys from ids. No direct DOM manipulation (`document.*`, `innerHTML`). A ref may be used only to move focus.
- useEffect only to synchronise with something outside React, with cleanup; abort requests on unmount; ignore outdated responses.

## API and errors
- Base URL only from `import.meta.env.VITE_API_BASE_URL`; no hardcoded URL anywhere else.
- Every load has loading, empty and error states with retry. Every save disables repeat submission while pending and keeps the user's input on failure.
- Errors are RFC 9457 Problem Details: show `detail`; map `errors[].field` to the form field. Never swallow an error.
- Use `allowed_transitions` from the ticket; do not copy transition rules into the frontend.

## Accessibility
- Semantic HTML, one h1 per page, headings in order, a skip link, landmarks. Native elements before ARIA.
- Every control has a visible label. Errors use aria-invalid and aria-describedby; focus moves to the first invalid field.
- Never use `disabled` on the focused control while saving; use aria-disabled and ignore the action, so focus is kept.
- Status and priority are text, not colour alone. Visible focus. Contrast at least 4.5:1. Targets at least 24px. Works at 320px width.

## Tests and dependencies
- Vitest and Testing Library; query by role and label; mock only fetch. Test loading, empty, error, retry, validation, server errors, double submit, filters, status change and comments. Never weaken a test.
- No new dependencies. Change only the files the current step names.
