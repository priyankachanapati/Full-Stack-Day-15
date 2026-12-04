"""Shared settings for the Day 14 activities. The key is read from the environment only."""

import json
import os
import time
from collections.abc import Callable

import httpx

SYSTEM_PROMPT = (
    "You are a concise assistant for an internal IT help desk. "
    "Answer in at most three sentences and do not use lists."
)
USER_PROMPT = "Why should every support ticket have a priority, and who should decide it?"
MODEL = os.getenv("AI_MODEL", "openai/gpt-oss-20b")
GROQ_OPENAI_BASE_URL = "https://api.groq.com/openai/v1"  # Groq's OpenAI-compatible endpoint
DEFAULT_TIMEOUT = float(os.getenv("AI_TIMEOUT_SECONDS", "20"))
MAX_RETRIES = 2


def api_key() -> str:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise SystemExit(
            "GROQ_API_KEY is not set. Put it in 01-Code/.env (never commit it) and run:\n"
            "  uv run --env-file ../.env python -m activities.<name>"
        )
    return key


class RateLimited(Exception):
    def __init__(self, retry_after: float | None) -> None:
        super().__init__("rate limited")
        self.retry_after = retry_after


def retry_after_seconds(error: Exception) -> float | None:
    response = getattr(error, "response", None)
    value = response.headers.get("retry-after") if response is not None else None
    try:
        return float(value) if value else None
    except ValueError:
        return None


def with_rate_limit_retries[T](
    call: Callable[[], T],
    max_retries: int = MAX_RETRIES,
    sleep: Callable[[float], None] | None = None,
    say: Callable[[str], None] = print,
) -> T:
    """Runs `call`; on RateLimited waits (Retry-After, else 1 s, 2 s ...) and tries again."""
    for attempt in range(max_retries + 1):
        try:
            return call()
        except RateLimited as exc:
            if attempt == max_retries:
                raise
            wait = min(exc.retry_after or 2**attempt, 10)
            say(f"[429] rate limited, waiting {wait:g} s before retry {attempt + 1}/{max_retries}")
            (sleep or time.sleep)(wait)
    raise AssertionError("unreachable")


def simulated_429_transport() -> httpx.MockTransport:
    """For the --simulate-429 demo only: every request gets HTTP 429 with Retry-After: 1."""

    def reply(request: httpx.Request) -> httpx.Response:
        body = {
            "error": {"message": "Rate limit reached (simulated)", "code": "rate_limit_exceeded"}
        }
        return httpx.Response(429, json=body, headers={"retry-after": "1"})

    return httpx.MockTransport(reply)


def print_usage(label: str, **counts: int | None) -> None:
    print(f"\n[{label}] " + json.dumps(counts))
