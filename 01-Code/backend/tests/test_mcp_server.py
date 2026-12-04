"""The ticket MCP server over stdio, tested with the official MCP client (real subprocess)."""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from agent_data import make_tickets
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from ticket_api import models, security
from ticket_api.agent import approvals

SRC = Path(__file__).parents[1] / "src"


def env(db, token: str | None) -> dict[str, str]:
    values = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": str(SRC),
        "DATABASE_URL": db.get_bind().url.render_as_string(hide_password=False),
        "JWT_SECRET": os.environ["JWT_SECRET"],
        "TICKET_MCP_TRACE_ID": "a" * 32,
    }
    if token is not None:
        values["TICKET_MCP_TOKEN"] = token
    return values


def session(db, token, calls):
    """Starts the server, runs `calls(session)` and returns its result."""

    async def main():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "ticket_api.agent.mcp_server"], env=env(db, token)
        )
        with open(os.devnull, "w") as quiet:
            async with stdio_client(params, errlog=quiet) as (read, write):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    return await calls(client)

    return asyncio.run(main())


@pytest.fixture
def ids(db, people):
    return make_tickets(db, people)


@pytest.fixture
def owner_token(people):
    return security.create_token(people["owner"]["id"])


def payload(result) -> dict:
    text = result.content[0].text
    return json.loads(text[text.find("{") :])


def test_three_tools_are_registered_with_schemas_and_annotations(db, owner_token):
    tools = session(db, owner_token, lambda c: c.list_tools()).tools
    by_name = {t.name: t for t in tools}
    assert set(by_name) == {"search_tickets", "get_ticket", "add_comment"}
    for name in ("search_tickets", "get_ticket"):
        assert by_name[name].annotations.read_only_hint is True
        assert "Read-only" in by_name[name].description
    assert by_name["add_comment"].annotations.read_only_hint is False
    assert "requires human approval" in by_name["add_comment"].description
    schema = by_name["add_comment"].input_schema
    assert schema["required"] == ["ticket_id", "body"]
    assert schema["properties"]["ticket_id"]["minimum"] == 1
    assert schema["properties"]["body"]["maxLength"] == 1000
    ticket_id = by_name["get_ticket"].input_schema["properties"]["ticket_id"]
    assert (ticket_id["type"], ticket_id["minimum"]) == ("integer", 1)  # Inspector exercise fix
    assert all("\n    " not in t.description for t in tools)  # docstring indentation removed
    limit = by_name["search_tickets"].input_schema["properties"]["limit"]
    assert (limit["minimum"], limit["maximum"], limit["default"]) == (1, 10, 5)
    for tool in tools:  # no argument can carry identity or permissions
        assert not {"user_id", "role", "admin", "approved"} & set(tool.input_schema["properties"])


def test_read_only_tools_answer_for_the_tokens_user(db, ids, owner_token):
    async def calls(client):
        found = await client.call_tool("search_tickets", {"query": "laptop"})
        mine = await client.call_tool("get_ticket", {"ticket_id": ids["laptop"]})
        theirs = await client.call_tool("get_ticket", {"ticket_id": ids["other_laptop"]})
        return found, mine, theirs

    found, mine, theirs = session(db, owner_token, calls)
    assert not found.is_error
    assert [t["id"] for t in payload(found)["untrusted_content"]["tickets"]] == [ids["laptop"]]
    assert payload(mine)["status"] == "in_progress"
    assert theirs.is_error and payload(theirs)["status"] == "not_found"


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("get_ticket", {"ticket_id": "abc"}),
        ("get_ticket", {"ticket_id": 0}),
        ("get_ticket", {"ticket_id": 1, "admin": True}),
        ("search_tickets", {"limit": 50}),
        ("add_comment", {"ticket_id": 1, "body": ""}),
        ("add_comment", {"ticket_id": 1, "body": "x", "approval_id": "approved"}),
        ("delete_ticket", {"ticket_id": 1}),
    ],
)
def test_invalid_calls_are_refused_and_logged(db, ids, owner_token, name, arguments):
    result = session(db, owner_token, lambda c: c.call_tool(name, arguments))
    assert result.is_error
    assert payload(result)["status"] in {"invalid"}
    entry = db.query(models.AgentToolCall).one()
    assert (entry.tool, entry.status, entry.trace_id) == (name, "invalid", "a" * 32)
    assert db.query(models.Comment).count() == 1


@pytest.mark.parametrize("token", [None, "not-a-jwt", "expired"])
def test_missing_or_bad_token_is_refused(db, ids, people, token):
    if token == "expired":
        from datetime import UTC, datetime, timedelta

        token = security.create_token(people["owner"]["id"], datetime.now(UTC) - timedelta(days=1))
    result = session(db, token, lambda c: c.call_tool("search_tickets", {}))
    assert result.is_error and payload(result)["status"] == "denied"


def test_add_comment_needs_an_approval_given_in_the_application(db, ids, people, owner_token):
    body = "Could you give me an update, please?"

    async def propose(client):
        return await client.call_tool("add_comment", {"ticket_id": ids["laptop"], "body": body})

    proposed = payload(session(db, owner_token, propose))
    assert (proposed["outcome"], proposed["written"]) == ("approval_required", False)
    assert db.query(models.Comment).count() == 1
    approval_id = proposed["approval_id"]
    args = {"ticket_id": ids["laptop"], "body": body, "approval_id": approval_id}

    not_yet = session(db, owner_token, lambda c: c.call_tool("add_comment", args))
    assert not_yet.is_error and payload(not_yet)["status"] == "denied"
    assert db.query(models.Comment).count() == 1

    user = db.get(models.User, people["owner"]["id"])
    approvals.decide(db, action_id=approval_id, user=user, approve=True, now=models.utc_now())

    written = session(db, owner_token, lambda c: c.call_tool("add_comment", args))
    assert not written.is_error and payload(written)["written"] is True
    db.expire_all()
    assert db.query(models.Comment).count() == 2
    again = session(db, owner_token, lambda c: c.call_tool("add_comment", args))
    assert again.is_error
    assert db.query(models.Comment).count() == 2
    wrote = [c.wrote for c in db.query(models.AgentToolCall).order_by(models.AgentToolCall.id)]
    assert wrote == [False, False, True, False]


def test_in_process_server_with_token_file(db, ids, people, monkeypatch, tmp_path):
    """Same server object, connected in-process (MCP SDK Client), so coverage is measured too.
    The token comes from a file, the way the MCP Inspector setup passes it."""
    from mcp import Client
    from sqlalchemy.orm import sessionmaker

    from ticket_api.agent import mcp_server

    token_file = tmp_path / "token"
    token_file.write_text(security.create_token(people["owner"]["id"]))
    monkeypatch.setenv("TICKET_MCP_TOKEN_FILE", str(token_file))
    monkeypatch.setattr(mcp_server, "_sessions", sessionmaker(bind=db.get_bind()))

    async def main():
        async with Client(mcp_server.server) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            ok = await client.call_tool("get_ticket", {"ticket_id": ids["laptop"]})
            extra = await client.call_tool("get_ticket", {"ticket_id": 1, "role": "admin"})
            pending = await client.call_tool("add_comment", {"ticket_id": ids["vpn"], "body": "Hi"})
            token_file.write_text("")
            no_token = await client.call_tool("search_tickets", {})
            monkeypatch.setenv("TICKET_MCP_TOKEN_FILE", str(tmp_path / "missing"))
            missing_file = await client.call_tool("search_tickets", {})
            return names, ok, extra, pending, no_token, missing_file

    names, ok, extra, pending, no_token, missing_file = asyncio.run(main())
    assert names == {"search_tickets", "get_ticket", "add_comment"}
    assert payload(ok)["id"] == ids["laptop"]
    assert extra.is_error and "Extra inputs" in payload(extra)["error"]
    assert payload(pending)["outcome"] == "approval_required"
    assert no_token.is_error and payload(no_token)["status"] == "denied"
    assert missing_file.is_error and payload(missing_file)["status"] == "denied"
    assert db.query(models.Comment).count() == 1
