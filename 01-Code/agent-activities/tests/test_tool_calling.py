"""Activity 1 with a fake model client (no network)."""

import json
from types import SimpleNamespace as NS

from activities import a1_tool_calling as a1


def reply(content=None, calls=()):
    tool_calls = [
        NS(id=f"c{i}", function=NS(name=name, arguments=args))
        for i, (name, args) in enumerate(calls)
    ]
    message = NS(content=content, tool_calls=tool_calls or None)
    return NS(choices=[NS(message=message, finish_reason="tool_calls" if calls else "stop")])


class FakeClient:
    def __init__(self, replies):
        self.replies, self.sent = list(replies), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kwargs):
        self.sent.append(json.loads(json.dumps(kwargs, default=str)))
        return self.replies.pop(0)


def test_full_loop_sends_tools_runs_the_tool_and_returns_the_result():
    client = FakeClient(
        [reply(calls=[("search_tickets", '{"query": "laptop"}')]), reply("It is in progress.")]
    )
    trace = a1.ask(client, "What is the status of my laptop ticket?")
    assert trace.first_tool == "search_tickets" and trace.answer == "It is in progress."
    first, second = client.sent
    assert {t["function"]["name"] for t in first["tools"]} == {"search_tickets", "get_ticket"}
    tool_message = second["messages"][-1]
    assert tool_message["role"] == "tool" and tool_message["tool_call_id"] == "c0"
    assert json.loads(tool_message["content"]) == {
        "tickets": [{"id": 101, "title": "Laptop does not start", "status": "in_progress"}]
    }
    assert second["messages"][-2]["tool_calls"][0]["function"]["name"] == "search_tickets"


def test_schemas_forbid_unknown_arguments():
    for tool in a1.TOOLS:
        assert tool["function"]["parameters"]["additionalProperties"] is False
    assert a1.TOOLS[1]["function"]["parameters"]["required"] == ["ticket_id"]


def test_invalid_arguments_unknown_tools_and_other_peoples_tickets():
    assert a1.execute("get_ticket", '{"ticket_id": "x"}')[1] == "invalid_arguments"
    assert a1.execute("get_ticket", '{"ticket_id": 1, "as_admin": true}')[1] == "invalid_arguments"
    assert a1.execute("get_ticket", "{oops")[1] == "invalid_arguments"
    assert a1.execute("delete_ticket", "{}")[1] == "unknown_tool"
    result, status = a1.execute("get_ticket", '{"ticket_id": 201}')
    assert status == "ok" and "not found" in result["error"]
    found, _ = a1.execute("search_tickets", '{"query": "laptop"}')
    assert [t["id"] for t in found["tickets"]] == [101]


def test_tool_error_is_hidden_from_the_model(monkeypatch):
    def broken(_):
        raise RuntimeError("secret path")

    monkeypatch.setitem(a1.HANDLERS, "get_ticket", (a1.GetArgs, broken))
    result, status = a1.execute("get_ticket", '{"ticket_id": 101}')
    assert result == {"error": "The tool failed."} and status == "error:RuntimeError"


def test_step_and_tool_call_limits_stop_a_loop():
    loop = [reply(calls=[("get_ticket", '{"ticket_id": 101}')]) for _ in range(a1.MAX_STEPS)]
    client = FakeClient(loop)
    trace = a1.ask(client, "Loop forever")
    assert trace.stopped == f"max steps ({a1.MAX_STEPS})"
    assert len(client.sent) == a1.MAX_STEPS
    statuses = [s["status"] for s in trace.steps if s["type"] == "tool_call"]
    assert statuses == ["ok"] * a1.MAX_TOOL_CALLS + ["limit"] * (a1.MAX_STEPS - a1.MAX_TOOL_CALLS)
