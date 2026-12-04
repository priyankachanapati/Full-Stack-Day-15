# Day 15 – AI usage log

Accurate record of which tool did what. Tools used: **Claude Code** (Anthropic, model Claude Opus 5.5) as the
implementation agent; **Groq** (`openai/gpt-oss-20b`; two extra runs with `qwen/qwen3.8-27b`) as the model provider inside
the application, the activity and the scenario runs. Cursor and OpenCode were not used (FS07 does not name them).

| Date (2026-12-03/04) | Who / tool | What happened |
|---|---|---|
| Start | Learner | Asked Claude Code to complete Day 15 end to end from the Day 14 application, with honest evidence, Groq as provider, and no merge without approval. |
| Inspection | Claude Code | Read the curriculum rows A136–A144 and the Day 14 code (auth, roles, models, routes, AI package, tests, rules). Ran the baseline: 289 backend, 24 activity, 77 frontend tests. |
| SDK check | Claude Code | Checked that the OpenAI Agents SDK runs on Groq with an MCP stdio server (one live prototype call) and how its approval pause works. |
| Backend | Claude Code | Wrote the tool layer, approvals, tool-call log, MCP server, agent runner, executor, routes, migration and 91 new backend tests; extended the authorization matrix and OpenAPI contract; moved `visible_to` to `security.py` (no behaviour change). |
| Frontend | Claude Code | Wrote the Ticket Assistant page, tool-activity table, approval card and 8 tests; 3 Playwright tests and an agent mode for the e2e stub provider. Renamed the nav link to "Ticket agent" after two Day 14 e2e locators became ambiguous. |
| Activity 1 | Claude Code | Wrote the hand-written tool loop (Groq SDK) and 5 offline tests; live run 5/5 correct tool. |
| Scenarios | Claude Code | Wrote the scenario runner; pass rules fixed in code before the runs. run-1 8/8 (prompt v1). |
| MCP Inspector | Claude Code | Introduced the schema error on purpose (commit `c180491`), tested it in the Inspector UI and CLI, fixed it (`a6b114d`), added a regression test (the existing tests had missed it) and removed docstring indentation the Inspector showed in tool descriptions. |
| Findings while running | Claude Code | (1) Live UI: the model drafted instead of calling add_comment → prompt v2 (v1 kept). (2) run-2 6/8: model added an unrequested status filter → search hint and clearer descriptions; run-3 and run-4 8/8. (3) SDK sent a generic message on malformed JSON and nothing was logged → `failure_error_function` logs it. (4) MCP SDK silently dropped unknown arguments → guard middleware. (5) `run-tests.sh` hid a lint failure → prints it now. |
| Live evidence | Claude Code | Ran the app with real Groq on synthetic demo databases and captured screenshots with Playwright; scans; e2e with stub and with real Groq. Key read from an untracked env file outside the repository, never printed. |
| Not done by AI | Learner | Videos, knowledge check, reading/approving this work, demo, reviewer scoring, LMS submission, merging the PR. |
