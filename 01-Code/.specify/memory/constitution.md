# Ticket Application Constitution

## Core Principles

### I. Specification first
No feature code before its spec, plan and tasks are committed. Every task names the requirements it fulfils; every requirement has a task and a test.

### II. Security is preserved
Authentication, backend-enforced roles and ticket ownership stay as they are. New endpoints require a signed-in user and return only data that user may see. No secrets in code.

### III. Tests prove behaviour
Existing tests are not removed or weakened. Rules are tested with fixed times, never the real clock. Unit, API and end-to-end tests pass before review.

### IV. One place for each rule
A business rule lives in one backend module. Routes and the frontend use its result and do not repeat it.

### V. Simple and consistent
Follow existing patterns, types, errors (Problem Details) and accessibility rules. No new dependency or feature without a requirement. All times are timezone-aware UTC.

### VI. Honest AI use
Tools, prompts, corrections and reviews are recorded as they happened. Peer review is never assumed.

## Governance
The spec decides what is built. A change of rule changes the spec first. Conflicts with this document are listed in the plan.

**Version**: 1.0.0 | **Ratified**: 2026-12-01 | **Last Amended**: 2026-12-01
