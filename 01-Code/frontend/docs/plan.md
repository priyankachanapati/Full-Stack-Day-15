# Lab plan

Written with OpenCode 2.3.2 (opencode/big-pickle, plan agent); session in 03-Evidence/lab/01-plan.txt.

Corrections made in the plan check before building:
1. A skip link to #main would change the hash and trigger the not-found route: it must focus main through a ref and prevent the hash change.
2. Use the output element instead of role="status" (lint rule prefer-tag-over-role).
3. No page-size selector: not requested. Page size is 10. After a create, offset returns to 0.

# Plan: ticket frontend

## 1. Contract check (source: `docs/ticket-api-openapi.json`)
- Used: `GET /users`; `GET /tickets` (`status`, `priority`, `limit` 1–100, `offset` ≥0 → `TicketPage`); `POST /tickets`; `GET /tickets/{id}`; `PATCH /tickets/{id}/status`; `GET|POST /tickets/{id}/comments`.
- Contract allows but the app will not call: `GET /health`, `POST /users`, `PATCH /tickets/{id}` (no edit form in scope).
- Types mirror the schema exactly: integer ids, `TicketPage.items/total/limit/offset`, comments as a bare array, `allowed_transitions` string union array, `Problem` with optional `errors[{field,message}]`.
- Errors arrive as `application/problem+json`; 409 only exists on status change (and user creation, unused). No invented fields or endpoints.

## 2. Files and responsibilities
**Types**
- `src/types/ticket.ts`: `TicketStatus`, `TicketPriority` string unions; `Ticket`, `TicketPage`, `Comment`, `User`, `TicketCreateInput`, `CommentCreateInput`, `StatusUpdateInput`; `ProblemDetails`, `FieldError`; `TicketFilters`, `PaginationState`. No enums, no `any`.

**Services**
- `src/services/api.ts`: one `request<T>(path, {method, body, signal})` wrapper. Base URL only from `import.meta.env.VITE_API_BASE_URL`; JSON headers; parses JSON; on non-2xx throws `ApiError { status, title, detail, fieldErrors: Record<string,string> }` built from Problem Details (falls back to status text when body is not JSON); wraps network failures as a readable message; rethrows `AbortError` untouched.
- `src/services/ticketService.ts`: `listUsers`, `listTickets`, `createTicket`, `getTicket`, `updateTicketStatus`, `listComments`, `createComment`. `URLSearchParams` with `undefined` omitted; ids interpolated and validated as integers before calling. No React imports.

**Hooks**
- `useHashRoute`: module store + `useSyncExternalStore` over `hashchange`; parses `#/` → `{name:'list'}`, `#/tickets/<int>` → `{name:'detail', id}`; anything else → `{name:'notFound'}`. Snapshot memoised by raw hash for referential stability; `getServerSnapshot` returns list. State: the route only.
- `useUsers`: `users`, `selectedUserId`, `status:'loading'|'success'|'error'`, `error`. Loads once at App level, aborts on unmount, ignores stale responses; retry. Preselects the first user when available; exposes `selectUser`.
- `useTickets`: `items,total,limit,offset,filters,status,error` + `setStatusFilter`, `setPriorityFilter` (both reset `offset` to 0), `setOffset`, `setLimit`, `reload`. One effect fetches on filters/limit/offset/reload nonce, aborts previous request, keeps last good data out of stale success.
- `useTicket(id)`: `ticket`, `ticketStatus`, `ticketError`; `comments`, `commentsStatus`, `commentsError`, `retryComments`; `changeStatus` (pending flag, 409 vs other error split), `addComment` (pending, appends returned comment), `reloadTicket`, `reloadComments`. Aborts on unmount/id change; ignores outdated responses.

**Components** (each <120 lines, named exports, `<Props>` interfaces)
- `FormField`: label + input/textarea/select wiring via `useId`; `aria-invalid`, `aria-describedby` for hint and error, error text linked to the control.
- `UserSelect`: select labelled "Acting as" from `GET /users`; explicit loading, empty ("No users available"), error + retry; never renders an empty select without explanation.
- `TicketCard`: anchor to `#/tickets/<id>`, title, `StatusBadge`, `PriorityBadge`, requester, `updated_at`; stable `key={ticket.id}` in the list.
- `TicketList`: `ul` of cards; delegates loading/empty/error to shared states.
- `TicketFilters`: labelled status and priority selects with an "All" option matching `undefined`.
- `Pagination`: range text, previous/next using `offset`/`limit`/`total`, limit select (10/20/50), `aria-disabled` at bounds.
- `CreateTicketForm`: title, description, priority, acting requester; disabled-by-`aria-disabled` submit while pending; input preserved on failure; field-error mapping.
- `TicketDetail`: `<dl>` of id, title, description, status, priority, requester, timestamps; not colour-only.
- `StatusChange`: select built only from `ticket.allowed_transitions`; empty list → "No status changes available"; pending, 409 detail, other errors.
- `CommentList`: list by id with author name (fallback `#id`), body, `created_at`; loading/empty/error + retry.
- `CommentForm`: textarea 1–1000 after trim, author = acting user, pending state, keeps text on failure.
- `StatusBadge` / `PriorityBadge`: humanised text (`in progress`), class for colour plus visible text; contrast ≥4.5:1.
- `LoadingState` (`role="status"`), `EmptyState`, `ErrorState` (`role="alert"` + retry button).

**Pages / shell / styles**
- `TicketsPage`: single `h1`; create section; "Acting as" gate message when no user; filters; list; pagination; post-create `role="status"` success message with link to the new ticket and a list reload with current filters/page.
- `TicketDetailPage`: `h1` = ticket title; back link; detail; status change; comments; 404 notice with link back; separate loading/error/retry for ticket and comments.
- `App.tsx`: skip link → `#main`, banner with nav "Tickets" and `UserSelect` (App-level `useUsers` so selection survives navigation), `main#main` renders the routed page, `notFound` fallback with link to `#/`. Move focus to the page heading once per route change via a ref (only permitted use).
- `src/index.css`: skip link, visible focus, 320px-safe layout, 24px targets, form/list/badge styles, no colour-only signalling.

## 3. Validation and errors
- Client rules equal the API **after `trim()`**: title 3–100, description 1–2000, comment 1–1000; priority in the union; requester/author must be a loaded user id.
- On submit: trim payload, validate all fields, focus first invalid field, set `aria-invalid`/`aria-describedby`. Server `errors[].field` is merged into the same field map (`title`, `description`, `priority`, `requester_id`, `body`, `author_id`, `status`); `detail` is always shown, never swallowed.
- Pending saves ignore repeat activations and keep focus; buttons use `aria-disabled`.
- Status change 409: show `detail` inline, then `reloadTicket()`; 404/422/network show their `detail`.
- Users request failed → retry in `UserSelect` and a page-level notice; empty → explanatory text and both forms blocked from submitting with a clear reason. Aborts never surface as errors.

## 4. Tests (Vitest + Testing Library, only `fetch` mocked)
- `api`: JSON success, problem+json → `ApiError` with field map, non-JSON error body, network failure, abort passthrough.
- Routing: default hash, `#/tickets/7`, hashchange re-render, unknown hash → not found.
- `TicketsPage`: loading, empty, error + retry, filter change resets offset and sends expected query string, limit/offset paging, card link, create success → reload + success message, validation messages, 422 field mapping, double-submit blocked, users empty and users failure.
- `TicketDetailPage`: fields rendered, status options exactly `allowed_transitions`, status success updates badge, 409 shows detail and reloads ticket, comments loading/empty/error/retry, add comment success and failure keeps text, double-submit blocked, 404 page.
- Components: `FormField` label/aria wiring, badges expose text, pagination bounds.
- Finish each stage with `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build` and show results.

## 5. Four build stages
1. **Foundation**: `types/ticket.ts`, `api.ts`, `ticketService.ts`, `useHashRoute`, `useUsers`, `UserSelect`, badges, shared state components, App shell routing, CSS base; tests for `api`, routing, `UserSelect`.
2. **Tickets list**: `useTickets`, `TicketFilters`, `Pagination`, `TicketCard`, `TicketList`, `CreateTicketForm`, `FormField`, `TicketsPage`; list/create/filter/paging tests.
3. **Detail**: `useTicket`, `TicketDetail`, `StatusChange`, `CommentList`, `CommentForm`, `TicketDetailPage`; status 409, comments and 404 tests.
4. **Hardening**: accessibility pass (skip link, one `h1`, labels, focus, aria, 320px, contrast, 24px targets), full test matrix, all four commands green.
