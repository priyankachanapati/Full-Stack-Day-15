"""Streaming chat as newline-delimited JSON events: delta*, then done or error.

The first event is read before the HTTP response starts, so a provider that is down, slow or
rate-limited gives a proper error status instead of an empty stream. Later failures are sent
as an `error` event, because the status code has already been sent by then.
"""

import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Callable, Sequence
from pathlib import Path

from ticket_api.ai import pii
from ticket_api.ai.provider import Provider, ProviderError, StreamEvent, Usage

logger = logging.getLogger("ticket_api.ai")

PROMPT_VERSION = "chat-v2"  # v2: plain text only; v1 answers showed raw Markdown
PROMPT = (Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.md").read_text()
MAX_TOKENS = 1024


def build_messages(history: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    masked = [
        {
            "role": m["role"],
            "content": pii.mask(m["content"]).text if m["role"] == "user" else m["content"],
        }
        for m in history
    ]
    return [{"role": "system", "content": PROMPT}, *masked]


def line(event: dict) -> bytes:
    return (json.dumps(event) + "\n").encode()


async def open_stream(
    provider: Provider, history: Sequence[dict[str, str]]
) -> tuple[StreamEvent, AsyncIterator[StreamEvent]]:
    """Starts the stream and returns its first event. Raises ProviderError before any output."""
    events = provider.stream(build_messages(history), max_tokens=MAX_TOKENS)
    try:
        first = await anext(events)
    except StopAsyncIteration:
        first = StreamEvent()
    return first, events


async def relay(
    first: StreamEvent,
    events: AsyncIterator[StreamEvent],
    provider: Provider,
    is_disconnected: Callable[[], object],
    clock: Callable[[], float] = time.perf_counter,
) -> AsyncIterator[bytes]:
    request_id = uuid.uuid4().hex
    started = clock()
    usage, outcome, characters = Usage(), "completed", 0
    try:
        event: StreamEvent | None = first
        while event is not None:
            if event.usage is not None:
                usage = event.usage
            if event.text:
                characters += len(event.text)
                yield line({"type": "delta", "text": event.text})
            if await is_disconnected():
                outcome = "client_disconnected"
                return
            event = await anext(events, None)
        yield line(
            {
                "type": "done",
                "request_id": request_id,
                "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens},
            }
        )
    except ProviderError as exc:
        outcome = f"error:{exc.kind}"
        yield line({"type": "error", "message": "The answer was interrupted. Please try again."})
    finally:
        await events.aclose()  # closes the upstream request, also when the client disconnected
        logger.info(
            "ai_chat %s",
            json.dumps(
                {
                    "request_id": request_id,
                    "provider": provider.name,
                    "model": provider.model,
                    "outcome": outcome,
                    "output_characters": characters,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "latency_ms": round((clock() - started) * 1000),
                }
            ),
        )


__all__ = ["ProviderError", "open_stream", "relay"]
