"""Model provider access behind one small interface, so another provider can be added later.

Only Groq is implemented (the learner's decision for Day 14). The SDK's own retries are switched
off: retries happen in one visible place (`triage.py`) so they can be tested and logged.
"""

import os
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from ticket_api.ai.settings import AiSettings

Message = dict[str, str]
ErrorKind = Literal[
    "not_configured",
    "timeout",
    "rate_limited",
    "unavailable",
    "auth",
    "bad_request",
    "invalid_output",
]


class ProviderError(Exception):
    """A provider failure with a safe, fixed message; the original error is kept as the cause."""

    def __init__(self, kind: ErrorKind, retryable: bool, retry_after: float | None = None) -> None:
        super().__init__(kind)
        self.kind, self.retryable, self.retry_after = kind, retryable, retry_after


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens
        )


@dataclass(frozen=True)
class Completion:
    text: str
    usage: Usage
    model: str


@dataclass(frozen=True)
class StreamEvent:
    """Either a piece of text or, at the end, the usage."""

    text: str = ""
    usage: Usage | None = None


class Provider(Protocol):
    name: str
    model: str

    def complete(
        self, messages: Sequence[Message], *, json_schema: dict | None, max_tokens: int
    ) -> Completion: ...

    def stream(
        self, messages: Sequence[Message], *, max_tokens: int
    ) -> AsyncIterator[StreamEvent]: ...


def _retry_after(error: Exception) -> float | None:
    response = getattr(error, "response", None)
    value = response.headers.get("retry-after") if response is not None else None
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def map_groq_error(error: Exception) -> ProviderError:
    import groq

    if isinstance(error, groq.APITimeoutError):  # subclass of APIConnectionError: check first
        return ProviderError("timeout", retryable=True)
    if isinstance(error, groq.APIConnectionError):
        return ProviderError("unavailable", retryable=True)
    if isinstance(error, groq.RateLimitError):
        return ProviderError("rate_limited", retryable=True, retry_after=_retry_after(error))
    if isinstance(error, groq.AuthenticationError | groq.PermissionDeniedError):
        return ProviderError("auth", retryable=False)
    if isinstance(error, groq.BadRequestError):
        body = error.body if isinstance(error.body, dict) else {}
        details = body.get("error", body) if isinstance(body.get("error", body), dict) else {}
        if details.get("code") == "json_validate_failed":
            # Groq checked the model's output against the schema and it did not match.
            return ProviderError("invalid_output", retryable=True)
        return ProviderError("bad_request", retryable=False)
    if isinstance(error, groq.APIStatusError) and error.status_code >= 500:
        return ProviderError("unavailable", retryable=True)
    return ProviderError("unavailable", retryable=False)


class GroqProvider:
    name = "groq"

    def __init__(
        self,
        settings: AiSettings,
        api_key: str,
        http_client: object | None = None,
        async_http_client: object | None = None,
    ) -> None:
        """The optional HTTP clients exist for tests (simulated timeouts and 429s)."""
        import groq

        self.model = settings.model
        options = {
            "api_key": api_key,
            "timeout": settings.timeout_seconds,
            "max_retries": 0,
            "base_url": settings.base_url,
        }
        self._client = groq.Groq(**options, http_client=http_client)
        self._async_client = groq.AsyncGroq(**options, http_client=async_http_client)
        self._groq = groq

    def _options(self, json_schema: dict | None, max_tokens: int) -> dict:
        options: dict = {"model": self.model, "max_completion_tokens": max_tokens}
        if self.model.startswith("openai/gpt-oss"):
            options["reasoning_effort"] = "low"  # short reasoning keeps latency and tokens down
        if json_schema is not None:
            options["response_format"] = {"type": "json_schema", "json_schema": json_schema}
        return options

    def complete(
        self, messages: Sequence[Message], *, json_schema: dict | None, max_tokens: int
    ) -> Completion:
        try:
            response = self._client.chat.completions.create(
                messages=list(messages), **self._options(json_schema, max_tokens)
            )
        except self._groq.GroqError as exc:
            raise map_groq_error(exc) from exc
        usage = response.usage
        return Completion(
            text=response.choices[0].message.content or "",
            usage=Usage(usage.prompt_tokens, usage.completion_tokens) if usage else Usage(),
            model=response.model,
        )

    async def stream(
        self, messages: Sequence[Message], *, max_tokens: int
    ) -> AsyncIterator[StreamEvent]:
        try:
            stream = await self._async_client.chat.completions.create(
                messages=list(messages), stream=True, **self._options(None, max_tokens)
            )
        except self._groq.GroqError as exc:
            raise map_groq_error(exc) from exc
        try:
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield StreamEvent(text=chunk.choices[0].delta.content)
                usage = chunk.x_groq.usage if chunk.x_groq else None
                if usage is not None:
                    yield StreamEvent(usage=Usage(usage.prompt_tokens, usage.completion_tokens))
        except self._groq.GroqError as exc:
            raise map_groq_error(exc) from exc
        finally:
            await stream.close()  # stops the upstream request if the client went away


def build_provider(settings: AiSettings | None = None) -> Provider | None:
    """Returns the configured provider, or None when no key is set (manual triage only)."""
    settings = settings or AiSettings.from_env()
    if settings.provider != "groq":
        return None
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    return GroqProvider(settings, api_key) if api_key else None
