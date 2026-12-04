"""Triage service: validation, retry of invalid output, transient errors, fallback and logging."""

import json
import logging

import pytest
from ai_fakes import SUGGESTION, VALID, FakeClock, FakeProvider

from ticket_api.ai.provider import ProviderError
from ticket_api.ai.triage import JSON_SCHEMA, TriageService, TriageSuggestion, parse

TITLE, TEXT = "Laptop does not start", "Mail asha@example.com or call +44 20 7946 0958."


def service(provider, retries: int = 2, sleeps: list | None = None) -> TriageService:
    record = sleeps if sleeps is not None else []
    return TriageService(provider, max_retries=retries, sleep=record.append, clock=FakeClock())


def invalid(**changes) -> str:
    return json.dumps(SUGGESTION | changes)


def test_valid_output_is_returned_with_tokens_and_latency():
    provider = FakeProvider()
    result = service(provider).suggest(TITLE, TEXT)
    assert result.status == "ok" and result.error_kind is None
    assert result.suggestion == TriageSuggestion(**SUGGESTION)
    assert (result.attempts, result.invalid_outputs) == (1, 0)
    assert (result.usage.input_tokens, result.usage.output_tokens) == (100, 40)
    assert result.latency_ms == 250  # one FakeClock step between start and end
    assert len(result.request_id) == 32


def test_schema_sent_to_provider_allows_only_known_values():
    props = JSON_SCHEMA["schema"]["properties"]
    assert props["category"]["enum"] == [
        "access",
        "hardware",
        "software",
        "network",
        "facilities",
        "other",
    ]
    assert props["priority"]["enum"] == ["low", "medium", "high"]
    assert JSON_SCHEMA["strict"] is True
    assert JSON_SCHEMA["schema"]["additionalProperties"] is False


@pytest.mark.parametrize(
    "bad",
    [
        "not json at all",
        '{"category": "hardware"',
        invalid(category="printer"),
        invalid(priority="urgent"),
        invalid(confidence=1.7),
        invalid(reply=""),
        json.dumps({**SUGGESTION, "extra": "x"}),
        json.dumps({k: v for k, v in SUGGESTION.items() if k != "reply"}),
        "[]",
    ],
)
def test_parse_rejects_malformed_or_invalid_output(bad):
    with pytest.raises(ValueError):
        parse(bad)


def test_invalid_output_is_retried_once_with_the_reason():
    provider = FakeProvider(outputs=["oops", VALID])
    result = service(provider).suggest(TITLE, TEXT)
    assert result.status == "ok"
    assert (result.attempts, result.invalid_outputs) == (2, 1)
    assert (result.usage.input_tokens, result.usage.output_tokens) == (200, 80)
    repair = provider.calls[1]
    assert repair[-2] == {"role": "assistant", "content": "oops"}
    assert "not valid JSON" in repair[-1]["content"]


def test_value_outside_the_allowed_set_is_retried():
    provider = FakeProvider(outputs=[invalid(category="printer"), VALID])
    result = service(provider).suggest(TITLE, TEXT)
    assert result.status == "ok" and result.attempts == 2
    assert "category" in provider.calls[1][-1]["content"]


def test_invalid_output_twice_gives_manual_fallback_without_a_suggestion():
    provider = FakeProvider(outputs=["oops", invalid(priority="urgent"), VALID])
    result = service(provider).suggest(TITLE, TEXT)
    assert result.status == "unavailable"
    assert result.suggestion is None
    assert result.error_kind == "invalid_output"
    assert (result.attempts, result.invalid_outputs) == (2, 2)
    assert len(provider.calls) == 2  # retried once, not more


def test_provider_side_schema_failure_is_retried_once():
    provider = FakeProvider(outputs=[ProviderError("invalid_output", retryable=True), VALID])
    result = service(provider).suggest(TITLE, TEXT)
    assert (result.status, result.attempts, result.invalid_outputs) == ("ok", 2, 1)


def test_timeout_is_retried_with_backoff_then_succeeds():
    sleeps: list[float] = []
    provider = FakeProvider(outputs=[ProviderError("timeout", retryable=True), VALID])
    result = service(provider, sleeps=sleeps).suggest(TITLE, TEXT)
    assert (result.status, result.attempts) == ("ok", 2)
    assert sleeps == [0.5]


def test_rate_limit_waits_for_retry_after():
    sleeps: list[float] = []
    limited = ProviderError("rate_limited", retryable=True, retry_after=3)
    provider = FakeProvider(outputs=[limited, VALID])
    assert service(provider, sleeps=sleeps).suggest(TITLE, TEXT).status == "ok"
    assert sleeps == [3]


def test_long_retry_after_is_capped():
    sleeps: list[float] = []
    limited = ProviderError("rate_limited", retryable=True, retry_after=600)
    service(FakeProvider(outputs=[limited, VALID]), sleeps=sleeps).suggest(TITLE, TEXT)
    assert sleeps == [10.0]


@pytest.mark.parametrize("kind", ["timeout", "rate_limited", "unavailable"])
def test_transient_errors_stop_after_max_retries(kind):
    sleeps: list[float] = []
    provider = FakeProvider(outputs=[ProviderError(kind, retryable=True)])
    result = service(provider, retries=2, sleeps=sleeps).suggest(TITLE, TEXT)
    assert (result.status, result.error_kind, result.suggestion) == ("unavailable", kind, None)
    assert result.attempts == 3
    assert sleeps == [0.5, 1.0]


@pytest.mark.parametrize("kind", ["auth", "bad_request"])
def test_permanent_errors_are_not_retried(kind):
    provider = FakeProvider(outputs=[ProviderError(kind, retryable=False)])
    result = service(provider).suggest(TITLE, TEXT)
    assert (result.status, result.error_kind, result.attempts) == ("unavailable", kind, 1)


def test_no_provider_configured_gives_manual_fallback():
    result = service(None).suggest(TITLE, TEXT)
    assert (result.status, result.error_kind, result.attempts) == (
        "unavailable",
        "not_configured",
        0,
    )
    assert (result.provider, result.suggestion) == ("none", None)


def test_email_and_phone_are_masked_before_the_provider_sees_them():
    provider = FakeProvider()
    result = service(provider).suggest(TITLE, TEXT)
    sent = json.dumps(provider.calls)
    assert "asha@example.com" not in sent and "7946" not in sent
    assert "[EMAIL]" in sent and "[PHONE]" in sent
    assert (result.emails_masked, result.phones_masked) == (1, 1)
    system, user = provider.calls[0]
    assert system["role"] == "system" and "triage" in system["content"]
    assert user["content"].startswith("<ticket>") and TITLE in user["content"]


def test_log_line_has_tokens_latency_and_outcome_but_no_ticket_text(caplog):
    caplog.set_level(logging.INFO, logger="ticket_api.ai")
    result = service(FakeProvider(outputs=["oops", VALID])).suggest(TITLE, TEXT)
    [record] = [r for r in caplog.records if r.getMessage().startswith("ai_triage")]
    entry = json.loads(record.getMessage().removeprefix("ai_triage "))
    assert entry["request_id"] == result.request_id
    assert entry | {"request_id": "x"} == {
        "request_id": "x",
        "provider": "fake",
        "model": "fake-model",
        "prompt_version": "triage-v1",
        "status": "ok",
        "error_kind": None,
        "attempts": 2,
        "invalid_outputs": 1,
        "input_tokens": 200,
        "output_tokens": 80,
        "latency_ms": 250,
        "emails_masked": 1,
        "phones_masked": 1,
    }
    logged = caplog.text
    assert TITLE not in logged and "asha" not in logged and "7946" not in logged
    assert SUGGESTION["reply"] not in logged


def test_log_lines_can_also_go_to_a_file(tmp_path, monkeypatch):
    from ticket_api.ai import logs

    logger = logging.getLogger("ticket_api.ai")
    monkeypatch.setattr(logger, "handlers", [])
    monkeypatch.setenv("AI_LOG_FILE", str(tmp_path / "ai.log"))
    logs.configure()
    logs.configure()  # a second call adds nothing
    assert len(logger.handlers) == 2
    service(FakeProvider()).suggest(TITLE, TEXT)
    for handler in logger.handlers:
        handler.flush()
    line = (tmp_path / "ai.log").read_text()
    assert '"status": "ok"' in line and "asha" not in line
    logger.handlers[1].close()
