"""A scripted provider for tests. Tests never call a real model provider."""

import json
from collections.abc import AsyncIterator, Sequence

from ticket_api.ai.provider import Completion, ProviderError, StreamEvent, Usage

SUGGESTION = {
    "category": "hardware",
    "priority": "high",
    "reply": "Sorry your laptop will not start. Please hold the power button for 15 seconds.",
    "reason": "A device that does not start stops the person working.",
    "confidence": 0.9,
}
VALID = json.dumps(SUGGESTION)


class FakeProvider:
    name = "fake"
    model = "fake-model"

    def __init__(
        self,
        outputs: Sequence[str | Exception] = (VALID,),
        parts: Sequence[str | Exception] = ("Hello", ", how can I help?"),
        open_error: ProviderError | None = None,
    ) -> None:
        self.outputs = list(outputs)
        self.parts = list(parts)
        self.open_error = open_error
        self.calls: list[list[dict[str, str]]] = []
        self.stream_calls: list[list[dict[str, str]]] = []
        self.closed = False

    def complete(self, messages, *, json_schema, max_tokens) -> Completion:
        self.calls.append(list(messages))
        item = self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]
        if isinstance(item, Exception):
            raise item
        return Completion(text=item, usage=Usage(100, 40), model=self.model)

    async def stream(self, messages, *, max_tokens) -> AsyncIterator[StreamEvent]:
        self.stream_calls.append(list(messages))
        if self.open_error is not None:
            raise self.open_error
        try:
            for part in self.parts:
                if isinstance(part, Exception):
                    raise part
                yield StreamEvent(text=part)
            yield StreamEvent(usage=Usage(20, 5))
        finally:
            self.closed = True


class FakeClock:
    """Each call moves time forward by `step` seconds."""

    def __init__(self, step: float = 0.25) -> None:
        self.now, self.step = 0.0, step

    def __call__(self) -> float:
        self.now += self.step
        return self.now
