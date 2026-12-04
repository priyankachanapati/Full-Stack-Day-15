"""AI settings come from the environment only. The API key is never logged or returned."""

import os
from dataclasses import dataclass

DEFAULT_MODEL = "openai/gpt-oss-20b"


def _float(name: str, default: float, low: float, high: float) -> float:
    try:
        value = float(os.getenv(name, default))
    except ValueError:
        return default
    return min(max(value, low), high)


@dataclass(frozen=True)
class AiSettings:
    provider: str
    model: str
    timeout_seconds: float
    max_retries: int
    base_url: str | None

    @classmethod
    def from_env(cls) -> "AiSettings":
        return cls(
            provider=os.getenv("AI_PROVIDER", "groq").strip().lower(),
            model=os.getenv("AI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
            timeout_seconds=_float("AI_TIMEOUT_SECONDS", 20.0, 1.0, 120.0),
            max_retries=int(_float("AI_MAX_RETRIES", 2, 0, 5)),
            base_url=os.getenv("AI_BASE_URL") or None,
        )
