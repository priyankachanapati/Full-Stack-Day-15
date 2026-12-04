"""The Groq provider through the real SDK, with HTTP replaced by httpx mock transports."""

import asyncio
import json

import httpx
import pytest
from ai_fakes import VALID

from ticket_api.ai.provider import GroqProvider, ProviderError, build_provider
from ticket_api.ai.settings import DEFAULT_MODEL, AiSettings

SETTINGS = AiSettings(
    provider="groq", model=DEFAULT_MODEL, timeout_seconds=2, max_retries=0, base_url=None
)
MESSAGES = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]


def completion_body(text: str) -> dict:
    return {
        "id": "c1",
        "object": "chat.completion",
        "created": 1,
        "model": DEFAULT_MODEL,
        "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}
        ],
        "usage": {"prompt_tokens": 321, "completion_tokens": 54, "total_tokens": 375},
    }


def provider_with(handler) -> tuple[GroqProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    sync = httpx.Client(transport=httpx.MockTransport(record))
    return GroqProvider(SETTINGS, "test-key", http_client=sync), seen


def test_successful_call_returns_text_usage_and_sends_schema():
    provider, seen = provider_with(lambda r: httpx.Response(200, json=completion_body(VALID)))
    schema = {"name": "x", "strict": True, "schema": {"type": "object"}}
    result = provider.complete(MESSAGES, json_schema=schema, max_tokens=100)
    assert result.text == VALID
    assert (result.usage.input_tokens, result.usage.output_tokens) == (321, 54)
    body = json.loads(seen[0].content)
    assert body["response_format"] == {"type": "json_schema", "json_schema": schema}
    assert body["messages"] == MESSAGES and body["reasoning_effort"] == "low"
    assert seen[0].headers["authorization"] == "Bearer test-key"
    assert len(seen) == 1  # the SDK's own retries are off


def test_timeout_is_reported_as_retryable_timeout():
    def slow(request):
        raise httpx.ReadTimeout("timed out", request=request)

    provider, seen = provider_with(slow)
    with pytest.raises(ProviderError) as caught:
        provider.complete(MESSAGES, json_schema=None, max_tokens=10)
    assert (caught.value.kind, caught.value.retryable) == ("timeout", True)
    assert len(seen) == 1


def test_rate_limit_carries_retry_after():
    body = {
        "error": {"message": "Rate limit reached", "type": "tokens", "code": "rate_limit_exceeded"}
    }
    provider, _ = provider_with(
        lambda r: httpx.Response(429, json=body, headers={"retry-after": "7"})
    )
    with pytest.raises(ProviderError) as caught:
        provider.complete(MESSAGES, json_schema=None, max_tokens=10)
    assert (caught.value.kind, caught.value.retryable, caught.value.retry_after) == (
        "rate_limited",
        True,
        7.0,
    )


@pytest.mark.parametrize(
    ("status", "body", "kind", "retryable"),
    [
        (500, {"error": {"message": "boom"}}, "unavailable", True),
        (503, {"error": {"message": "over capacity"}}, "unavailable", True),
        (401, {"error": {"message": "Invalid API Key"}}, "auth", False),
        (400, {"error": {"message": "bad", "code": "model_not_found"}}, "bad_request", False),
        (
            400,
            {"error": {"message": "failed", "code": "json_validate_failed"}},
            "invalid_output",
            True,
        ),
    ],
)
def test_http_errors_map_to_safe_kinds(status, body, kind, retryable):
    provider, _ = provider_with(lambda r: httpx.Response(status, json=body))
    with pytest.raises(ProviderError) as caught:
        provider.complete(MESSAGES, json_schema=None, max_tokens=10)
    assert (caught.value.kind, caught.value.retryable) == (kind, retryable)
    assert "Invalid API Key" not in str(caught.value) and "boom" not in str(caught.value)


def test_connection_refused_is_unavailable():
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    provider, _ = provider_with(refuse)
    with pytest.raises(ProviderError) as caught:
        provider.complete(MESSAGES, json_schema=None, max_tokens=10)
    assert caught.value.kind == "unavailable"


def sse(*events: dict) -> bytes:
    return b"".join(f"data: {json.dumps(e)}\n\n".encode() for e in events) + b"data: [DONE]\n\n"


def chunk(text: str | None, usage: dict | None = None) -> dict:
    delta = {"content": text} if text is not None else {}
    return {
        "id": "c1",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": DEFAULT_MODEL,
        "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
        "x_groq": {"id": "r", "usage": usage} if usage else None,
    }


def test_stream_yields_text_pieces_then_usage():
    usage = {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15}
    body = sse(chunk("Hel"), chunk("lo"), chunk(None, usage))

    async def run() -> list:
        transport = httpx.MockTransport(
            lambda r: httpx.Response(
                200, content=body, headers={"content-type": "text/event-stream"}
            )
        )
        provider = GroqProvider(
            SETTINGS, "k", async_http_client=httpx.AsyncClient(transport=transport)
        )
        return [e async for e in provider.stream(MESSAGES, max_tokens=10)]

    events = asyncio.run(run())
    assert [e.text for e in events if e.text] == ["Hel", "lo"]
    assert [(e.usage.input_tokens, e.usage.output_tokens) for e in events if e.usage] == [(12, 3)]


def test_stream_open_error_is_mapped():
    async def run() -> None:
        transport = httpx.MockTransport(lambda r: httpx.Response(429, json={"error": {}}))
        provider = GroqProvider(
            SETTINGS, "k", async_http_client=httpx.AsyncClient(transport=transport)
        )
        async for _ in provider.stream(MESSAGES, max_tokens=10):
            pass

    with pytest.raises(ProviderError) as caught:
        asyncio.run(run())
    assert caught.value.kind == "rate_limited"


def test_no_key_means_no_provider(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert build_provider(SETTINGS) is None
    monkeypatch.setenv("GROQ_API_KEY", "  ")
    assert build_provider(SETTINGS) is None
    monkeypatch.setenv("GROQ_API_KEY", "k")
    assert isinstance(build_provider(SETTINGS), GroqProvider)
    other = AiSettings("openai", DEFAULT_MODEL, 2, 0, None)
    assert build_provider(other) is None


def test_settings_are_read_and_clamped(monkeypatch):
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "0.01")
    monkeypatch.setenv("AI_MAX_RETRIES", "99")
    monkeypatch.setenv("AI_MODEL", "llama-x")
    settings = AiSettings.from_env()
    assert (settings.timeout_seconds, settings.max_retries, settings.model) == (1.0, 5, "llama-x")
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "abc")
    assert AiSettings.from_env().timeout_seconds == 20.0
