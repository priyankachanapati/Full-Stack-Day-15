---
paths:
  - "frontend/**/*.tsx"
---
- Pages compose hooks and components; components never call fetch; network code is in `services/`.
- Load data with `useRequest`, save with `useSubmit`; show loading, empty, error and retry.
- Reuse FormField, StatusBadge, LoadingState, ErrorState. Function components, named exports, `<Name>Props`.
- Labels, linked errors, text as well as colour, visible focus; `aria-disabled` instead of `disabled` while saving.
- No `any`, no direct DOM changes, no hardcoded URL, no business rules copied from the backend.
- Tests with Testing Library by role and label; mock only fetch.
