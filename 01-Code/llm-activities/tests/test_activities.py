"""Offline tests: HTTP is replaced by httpx mock transports, so no key and no network are used."""

import asyncio
import io
import json

import groq
import httpx
import openai
import pytest

from activities import a1_groq_chat, a1_openai_responses, a2_stream_async, a2_stream_sync, common
from activities import a2_structured as structured


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(common.time, "sleep", lambda s: None)


def chat_body(text: str) -> dict:
    return {
        "id": "c",
        "object": "chat.completion",
        "created": 1,
        "model": common.MODEL,
        "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}
        ],
        "usage": {"prompt_tokens": 40, "completion_tokens": 12, "total_tokens": 52},
    }


def groq_client(handler) -> groq.Groq:
    return groq.Groq(
        api_key="k", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


# --- Activity 1A ----------------------------------------------------------------------------------


def test_a1_sends_system_and_user_and_prints_usage(monkeypatch, capsys):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json=chat_body("Priorities order the work."))

    monkeypatch.setattr(a1_groq_chat, "make_client", lambda t, s=False: groq_client(handler))
    assert a1_groq_chat.run(5) == 0
    out = capsys.readouterr().out
    assert "Priorities order the work." in out and '"total_tokens": 52' in out
    assert [m["role"] for m in seen[0]["messages"]] == ["system", "user"]


def test_a1_429_is_retried_with_retry_after_then_gives_up(capsys):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429, json={"error": {}}, headers={"retry-after": "1"})

    assert a1_groq_chat.run.__module__  # same code path as the --simulate-429 demo
    exit_code = a1_groq_chat.run(5, simulate_429=True)
    out = capsys.readouterr()
    assert exit_code == 2
    assert out.out.count("[429] rate limited, waiting 1 s") == common.MAX_RETRIES
    assert "Still rate limited" in out.err


def test_a1_429_then_success(monkeypatch, capsys):
    replies = iter(
        [httpx.Response(429, json={"error": {}}), httpx.Response(200, json=chat_body("ok"))]
    )
    monkeypatch.setattr(
        a1_groq_chat, "make_client", lambda t, s=False: groq_client(lambda r: next(replies))
    )
    assert a1_groq_chat.run(5) == 0
    assert "waiting 1 s" in capsys.readouterr().out  # no Retry-After: 1 s, then 2 s ...


@pytest.mark.parametrize(
    ("error", "code"),
    [(httpx.ReadTimeout, 3), (httpx.ConnectError, 4)],
)
def test_a1_timeout_and_network_errors_end_gracefully(monkeypatch, capsys, error, code):
    def handler(request):
        raise error("x", request=request)

    monkeypatch.setattr(a1_groq_chat, "make_client", lambda t, s=False: groq_client(handler))
    assert a1_groq_chat.run(5) == code
    assert "Traceback" not in capsys.readouterr().err


@pytest.mark.parametrize(("status", "code"), [(401, 5), (500, 6)])
def test_a1_status_errors(monkeypatch, status, code):
    monkeypatch.setattr(
        a1_groq_chat,
        "make_client",
        lambda t, s=False: groq_client(lambda r: httpx.Response(status, json={"error": {}})),
    )
    assert a1_groq_chat.run(5) == code


def test_missing_key_stops_with_a_clear_message(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(SystemExit, match="GROQ_API_KEY is not set"):
        common.api_key()


# --- Activity 1B ----------------------------------------------------------------------------------

RESPONSE = {
    "id": "resp_1",
    "object": "response",
    "created_at": 1,
    "model": common.MODEL,
    "status": "completed",
    "output": [
        {
            "type": "message",
            "id": "msg_1",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": "Responses answer.", "annotations": []}],
        }
    ],
    "usage": {
        "input_tokens": 33,
        "output_tokens": 9,
        "total_tokens": 42,
        "input_tokens_details": {"cached_tokens": 0},
        "output_tokens_details": {"reasoning_tokens": 0},
    },
    "parallel_tool_calls": True,
    "tool_choice": "auto",
    "tools": [],
}


def openai_client(handler) -> openai.OpenAI:
    return openai.OpenAI(
        api_key="k",
        base_url=common.GROQ_OPENAI_BASE_URL,
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_a1b_uses_instructions_and_input_on_the_groq_endpoint(monkeypatch, capsys):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=RESPONSE)

    monkeypatch.setattr(
        a1_openai_responses, "make_client", lambda t, s=False: openai_client(handler)
    )
    assert a1_openai_responses.run(5) == 0
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "https://api.groq.com/openai/v1/responses"
    assert (body["instructions"], body["input"]) == (common.SYSTEM_PROMPT, common.USER_PROMPT)
    out = capsys.readouterr().out
    assert "Responses answer." in out and '"total_tokens": 42' in out


def test_a1b_simulated_429_and_timeout(monkeypatch, capsys):
    assert a1_openai_responses.run(5, simulate_429=True) == 2

    def slow(request):
        raise httpx.ReadTimeout("x", request=request)

    monkeypatch.setattr(a1_openai_responses, "make_client", lambda t, s=False: openai_client(slow))
    assert a1_openai_responses.run(5) == 3


# --- Activity 2A ----------------------------------------------------------------------------------

EMAIL = {"id": "E9", "subject": "Hi", "body": "Ana Costa, Lumen Health. Can we meet Tuesday?"}
GOOD = json.dumps({"name": "Ana Costa", "company": "Lumen Health", "intent": "meeting_request"})


def scripted(*texts):
    replies = iter(texts)
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        item = next(replies)
        if isinstance(item, httpx.Response):
            return item
        return httpx.Response(200, json=chat_body(item))

    return groq_client(handler), seen


def test_schema_is_strict_and_closed():
    schema = structured.json_schema()
    assert schema["strict"] is True
    assert schema["schema"]["additionalProperties"] is False
    assert set(schema["schema"]["required"]) == {"name", "company", "intent"}


def test_valid_extraction_on_first_attempt():
    client, seen = scripted(GOOD)
    record = structured.extract(client, EMAIL)
    assert record["result"] == json.loads(GOOD)
    assert [a["valid"] for a in record["attempts"]] == [True]
    assert seen[0]["response_format"]["type"] == "json_schema"
    assert (record["input_tokens"], record["output_tokens"]) == (40, 12)


@pytest.mark.parametrize(
    "bad",
    [
        "not json",
        json.dumps({"name": "Ana", "company": "Lumen", "intent": "complaint"}),
        json.dumps({"name": " ", "company": "Lumen", "intent": "meeting_request"}),
        json.dumps({"name": "Ana", "intent": "meeting_request"}),
        json.dumps({"name": "Ana", "company": "L", "intent": "meeting_request", "x": 1}),
    ],
)
def test_invalid_output_is_retried_once_with_the_error(bad):
    client, seen = scripted(bad, GOOD)
    record = structured.extract(client, EMAIL)
    assert record["result"]["name"] == "Ana Costa"
    assert [a["valid"] for a in record["attempts"]] == [False, True]
    assert seen[1]["messages"][-1]["content"].startswith("Invalid:")


def test_two_invalid_outputs_give_an_explicit_error_not_a_guess():
    client, seen = scripted("nope", "still nope", GOOD)
    record = structured.extract(client, EMAIL)
    assert "result" not in record and "manual review" in record["error"]
    assert len(seen) == 2


def test_provider_schema_rejection_counts_as_invalid_and_is_retried():
    rejection = httpx.Response(400, json={"error": {"code": "json_validate_failed"}})
    client, _ = scripted(rejection, GOOD)
    record = structured.extract(client, EMAIL)
    assert record["attempts"][0]["valid"] is False and "result" in record


def test_injected_invalid_output_is_labelled_simulated_and_retried():
    client, seen = scripted(GOOD, GOOD)
    record = structured.extract(client, EMAIL, inject_invalid=True)
    assert "SIMULATED" in record["attempts"][0]["note"]
    assert [a["valid"] for a in record["attempts"]] == [False, True] and len(seen) == 2


# --- Activity 2B / 2C -----------------------------------------------------------------------------


def sse(*texts: str) -> bytes:
    def chunk(text, usage=None):
        delta = {"content": text} if text else {}
        return {
            "id": "c",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": common.MODEL,
            "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
            "x_groq": {"id": "x", "usage": usage} if usage else None,
        }

    events = [chunk(t) for t in texts]
    events.append(chunk(None, {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}))
    return b"".join(f"data: {json.dumps(e)}\n\n".encode() for e in events) + b"data: [DONE]\n\n"


def stream_response(request) -> httpx.Response:
    return httpx.Response(
        200, content=sse("Re", "port ", "it."), headers={"content-type": "text/event-stream"}
    )


def test_sync_stream_prints_pieces_as_they_arrive():
    out = io.StringIO()
    stats = a2_stream_sync.stream(groq_client(stream_response), out=out)
    assert out.getvalue() == "Report it."
    assert (stats["pieces"], stats["prompt_tokens"], stats["completion_tokens"]) == (3, 7, 3)
    assert stats["time_to_first_token_ms"] is not None


def test_async_streams_run_concurrently_with_the_heartbeat():
    out = io.StringIO()

    async def go():
        client = groq.AsyncGroq(
            api_key="k",
            max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(stream_response)),
        )
        return await a2_stream_async.run(client, out=out)

    results, ticks, _ = asyncio.run(go())
    assert {r["stream"] for r in results} == {"A", "B"}
    assert all(r["pieces"] == 3 and r["completion_tokens"] == 3 for r in results)
    assert out.getvalue().count("[A]") == 3 and out.getvalue().count("[B]") == 3
    assert ticks >= 1


def test_with_rate_limit_retries_uses_backoff_without_retry_after():
    waits = []
    attempts = iter([common.RateLimited(None), common.RateLimited(None), "done"])

    def call():
        item = next(attempts)
        if isinstance(item, Exception):
            raise item
        return item

    assert common.with_rate_limit_retries(call, sleep=waits.append, say=lambda s: None) == "done"
    assert waits == [1, 2]


def test_timeline_summary_and_sync_stream_records_arrivals():
    assert a2_stream_sync.timeline_text([]) == "no text arrived"
    text = a2_stream_sync.timeline_text([600, 610, 650])
    assert text.startswith("3 pieces, first at 600 ms, last at 650 ms, largest gap 40 ms")
    stats = a2_stream_sync.stream(groq_client(stream_response), out=io.StringIO())
    assert len(stats["arrivals_ms"]) == 3 and stats["arrivals_ms"] == sorted(stats["arrivals_ms"])
