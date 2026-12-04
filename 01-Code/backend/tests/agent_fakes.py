"""A scripted chat-completions model for agent tests (mocked: no network, no Groq).

The real OpenAI Agents SDK and the real ticket MCP server run; only the HTTP answers of the
model are scripted. Each request takes the next scripted answer and is recorded, so tests can
check what the model was sent (tool schemas, tool results).
"""

import json
from collections.abc import Callable

import httpx
from openai import AsyncOpenAI

from ticket_api.agent.runner import AgentSettings


def tool_call(name: str, arguments: dict | str, call_id: str = "call_1") -> dict:
    args = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {"id": call_id, "type": "function", "function": {"name": name, "arguments": args}}
        ],
    }


def text(content: str) -> dict:
    return {"role": "assistant", "content": content}


def completion(message: dict) -> dict:
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 1764800000,
        "model": "scripted-model",
        "choices": [
            {
                "index": 0,
                "message": message,
                "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


Step = dict | httpx.Response | Callable[[httpx.Request], httpx.Response]


class ScriptedModel:
    def __init__(self, steps: list[Step]) -> None:
        self.steps = list(steps)
        self.requests: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        if not self.steps:
            return httpx.Response(200, json=completion(text("(script finished)")))
        step = self.steps.pop(0)
        if callable(step):
            return step(request)
        if isinstance(step, httpx.Response):
            return step
        return httpx.Response(200, json=completion(step))

    def client(self) -> AsyncOpenAI:
        transport = httpx.MockTransport(self.handler)
        return AsyncOpenAI(
            api_key="test-key-not-real",
            base_url="https://scripted.invalid/openai/v1",
            max_retries=0,
            http_client=httpx.AsyncClient(transport=transport),
        )

    def tool_results(self) -> list[str]:
        """Tool results the model was sent, in order."""
        found = []
        for body in self.requests:
            found += [m["content"] for m in body["messages"] if m.get("role") == "tool"]
        texts = []
        for content in found:  # the SDK sends MCP results as a list of text parts
            if isinstance(content, list):
                content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
            texts.append(content if isinstance(content, str) else json.dumps(content))
        return texts


def settings(**changes) -> AgentSettings:
    values = {
        "model": "scripted-model",
        "base_url": "https://scripted.invalid/openai/v1",
        "max_steps": 6,
        "max_tool_calls": 6,
        "run_timeout": 60.0,
        "model_timeout": 10.0,
        "tool_timeout": 20.0,
    }
    return AgentSettings(**{**values, **changes})
