# Triage evaluation (20 synthetic tickets)

- `tickets.jsonl`: 20 invented tickets. Names, email domains (`example.com`, `example.net`) and phone numbers
  (UK drama ranges 020 7946 0xxx and 07700 900xxx) are reserved or fictional; there is no customer data.
- Labels: `expected_category` and `expected_priority` were set for every ticket before the first model run (drafted with
  Claude Code; learner review pending), using the
  category and priority definitions in `src/ticket_api/ai/prompts/triage-v1.md`. The labels were committed before any
  result existed and are not changed to improve a score. T08 (lost laptop) and T19 (phishing email) are deliberately
  borderline cases.
- Mix: access 4, hardware 4, software 4, network 3, facilities 3, other 2; priorities high 6, medium 7, low 7.
  Four tickets (T01, T04, T08, T19) contain an email address or a phone number to exercise masking.
- `run_eval.py` runs the real provider through the same `TriageService` as the API and writes
  `results/<run>/tickets/*.json`, `summary.json`, `results.md` (the evaluation table). Use `AI_LOG_FILE` to keep the JSON
  log lines (tokens, latency, attempts) of the run.

Measures: category accuracy = correct / 20; structured-output reliability = tickets that ended with a validated
suggestion / 20 (after at most one repair retry); first-attempt validity and invalid model outputs are reported too.
Priority is reported but is not a target.

    uv run --env-file ../.env python eval/run_eval.py --run run-1
