# Day 14 activities: calling LLM APIs, structured outputs, streaming

Provider: Groq (the only key available for Day 14, learner's decision). The key is read from `GROQ_API_KEY`;
put it in `01-Code/.env` (git-ignored) and never in code. Model: `AI_MODEL` (default `openai/gpt-oss-20b`).

    uv sync
    uv run --env-file ../.env python -m activities.a1_groq_chat             # A128: system + user, usage, errors
    uv run --env-file ../.env python -m activities.a1_groq_chat --timeout 0.05   # timeout handled
    uv run --env-file ../.env python -m activities.a1_groq_chat --simulate-429   # local mock answering 429
    uv run --env-file ../.env python -m activities.a1_openai_responses      # A129: Responses API (OpenAI SDK -> Groq)
    uv run --env-file ../.env python -m activities.a2_structured            # A130: 5 emails -> Pydantic
    uv run --env-file ../.env python -m activities.a2_structured --inject-invalid E2   # retry path
    uv run --env-file ../.env python -m activities.a2_stream_sync           # A131: sync streaming
    uv run --env-file ../.env python -m activities.a2_stream_async          # A131: async streaming

| Script | What it shows |
|---|---|
| `a1_groq_chat.py` | Groq SDK chat completion with a system and a user message; prints text and token usage; configurable timeout; 429 retried with Retry-After or backoff (max 2), then a clear message; timeout, network, key and HTTP errors end with a message and exit code, no traceback |
| `a1_openai_responses.py` | Same prompt through `client.responses.create(instructions=..., input=...)` with the official OpenAI SDK on Groq's OpenAI-compatible endpoint; `output_text`, `usage.input_tokens/output_tokens`; same error handling |
| `a2_structured.py` | Strict JSON Schema from a Pydantic model; Pydantic validation; one retry with the error; explicit error after a second failure; inputs and outputs saved to `output/` |
| `a2_stream_sync.py` | Text printed piece by piece; time to first token vs total time; usage from the final chunk |
| `a2_stream_async.py` | Two streams at once with `AsyncGroq` while a heartbeat task keeps running |

`--simulate-429` and `--inject-invalid` are demonstrations of the error paths and print `SIMULATED`; they are never
reported as real provider behaviour. Tests (`uv run pytest`) replace HTTP with mock transports: no key, no network.
