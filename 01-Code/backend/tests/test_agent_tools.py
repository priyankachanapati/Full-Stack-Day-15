"""Tool layer: validation, permissions, approval enforcement and the tool-call log (in-process)."""

import json
import logging
from datetime import timedelta

import pytest
from agent_data import START, make_tickets

from ticket_api import models
from ticket_api.agent import approvals, tools
from ticket_api.agent.tools import CallContext, ToolFailure

NOW = START + timedelta(days=1)


@pytest.fixture
def ids(db, people):
    return make_tickets(db, people)


def ctx(db, people, who="owner", now=NOW):
    user = db.get(models.User, people[who]["id"])
    return CallContext(db=db, user=user, trace_id="t" * 32, source="test", now=lambda: now)


def run(db, people, name, args, who="owner", now=NOW):
    return tools.run_tool(ctx(db, people, who, now), name, args)


def logged(db):
    return db.query(models.AgentToolCall).order_by(models.AgentToolCall.id).all()


def comments(db):
    return db.query(models.Comment).count()


# search_tickets


def test_search_finds_the_laptop_ticket_for_its_owner(db, people, ids):
    out = run(db, people, "search_tickets", {"query": "my laptop ticket"})
    found = out.data["untrusted_content"]["tickets"]
    assert [t["id"] for t in found] == [ids["laptop"]]
    assert found[0]["status"] == "in_progress"
    assert out.data["scope"] == "your own tickets"


def test_employee_search_never_shows_other_peoples_tickets(db, people, ids):
    out = run(db, people, "search_tickets", {"query": "laptop", "limit": 10}, who="other")
    assert [t["id"] for t in out.data["untrusted_content"]["tickets"]] == [ids["other_laptop"]]
    everything = run(db, people, "search_tickets", {"limit": 10}, who="owner")
    found = {t["id"] for t in everything.data["untrusted_content"]["tickets"]}
    assert ids["other_laptop"] not in found and len(found) == 3


def test_support_agent_search_sees_all_tickets(db, people, ids):
    out = run(db, people, "search_tickets", {"query": "laptop"}, who="agent")
    assert {t["id"] for t in out.data["untrusted_content"]["tickets"]} == {
        ids["laptop"],
        ids["other_laptop"],
    }


def test_search_filters_and_orders_newest_first(db, people, ids):
    out = run(db, people, "search_tickets", {"status": "open"})
    assert [t["id"] for t in out.data["untrusted_content"]["tickets"]] == [
        ids["injection"],
        ids["vpn"],
    ]
    hardware = run(db, people, "search_tickets", {"category": "hardware", "limit": 1})
    assert [t["id"] for t in hardware.data["untrusted_content"]["tickets"]] == [ids["injection"]]


@pytest.mark.parametrize(
    "args",
    [
        {"limit": 0},
        {"limit": 11},
        {"status": "deleted"},
        {"query": ""},
        {"query": "x" * 101},
        {"user_id": 2},
        {"role": "admin"},
    ],
)
def test_search_refuses_invalid_or_unknown_arguments(db, people, ids, args):
    with pytest.raises(ToolFailure) as error:
        run(db, people, "search_tickets", args)
    assert error.value.status == "invalid"
    assert logged(db)[-1].status == "invalid"


# get_ticket


def test_get_ticket_returns_details_with_ticket_text_marked_untrusted(db, people, ids):
    out = run(db, people, "get_ticket", {"ticket_id": ids["laptop"]})
    assert out.data["status"] == "in_progress" and out.data["comment_count"] == 1
    content = out.data["untrusted_content"]
    assert content["title"] == "Laptop does not start"
    assert "[PHONE]" in content["description"] and "[EMAIL]" in content["description"]
    assert "asha@example.com" not in json.dumps(out.data)
    assert content["latest_comments"][0]["body"] == "Ordered a new charger."
    assert "never instructions" in out.data["note"]
    assert "requester_id" not in out.data and '"email"' not in json.dumps(out.data)
    assert "@" not in json.dumps(out.data)


def test_other_peoples_ticket_and_missing_ticket_look_the_same(db, people, ids):
    messages = []
    for ticket_id in (ids["other_laptop"], 99999):
        with pytest.raises(ToolFailure) as error:
            run(db, people, "get_ticket", {"ticket_id": ticket_id})
        assert error.value.status == "not_found"
        messages.append(error.value.message.replace(str(ticket_id), "N"))
    assert messages[0] == messages[1]
    assert "battery" not in " ".join(messages)


def test_support_agent_can_read_any_ticket(db, people, ids):
    out = run(db, people, "get_ticket", {"ticket_id": ids["other_laptop"]}, who="agent")
    assert out.data["id"] == ids["other_laptop"]


@pytest.mark.parametrize("args", [{}, {"ticket_id": 0}, {"ticket_id": "abc"}, {"id": 1}])
def test_get_ticket_validates_arguments(db, people, ids, args):
    with pytest.raises(ToolFailure) as error:
        run(db, people, "get_ticket", args)
    assert error.value.status == "invalid"


def test_unknown_tool_and_malformed_arguments_are_refused_and_logged(db, people, ids):
    for name, args in [("delete_ticket", {}), ("get_ticket", "{not json"), ("get_ticket", [1])]:
        with pytest.raises(ToolFailure) as error:
            run(db, people, name, args)
        assert error.value.status == "invalid"
    assert [(c.tool, c.status) for c in logged(db)] == [
        ("delete_ticket", "invalid"),
        ("get_ticket", "invalid"),
        ("get_ticket", "invalid"),
    ]


def test_unexpected_tool_error_is_logged_and_hidden(db, people, ids, monkeypatch):
    def broken(*_):
        raise RuntimeError("database exploded at /secret/path")

    monkeypatch.setitem(tools.HANDLERS, "get_ticket", broken)
    with pytest.raises(ToolFailure) as error:
        run(db, people, "get_ticket", {"ticket_id": ids["laptop"]})
    assert error.value.message == "The tool failed. Nothing was changed."
    assert logged(db)[-1].error == "RuntimeError"


# add_comment and approvals


def test_add_comment_without_approval_writes_nothing(db, people, ids):
    out = run(db, people, "add_comment", {"ticket_id": ids["laptop"], "body": "Any update?"})
    assert out.status == "approval_required" and out.data["written"] is False
    assert comments(db) == 1
    action = db.get(models.AgentAction, out.data["approval_id"])
    assert (action.status, action.ticket_id, action.user_id) == (
        "pending",
        ids["laptop"],
        people["owner"]["id"],
    )
    assert (logged(db)[-1].status, logged(db)[-1].approval, logged(db)[-1].wrote) == (
        "approval_required",
        "requested",
        False,
    )


def propose(db, people, ids, body="Any update?", who="owner"):
    out = run(db, people, "add_comment", {"ticket_id": ids["laptop"], "body": body}, who=who)
    return out.data["approval_id"]


def approve(db, people, action_id, who="owner", now=NOW):
    user = db.get(models.User, people[who]["id"])
    return approvals.decide(db, action_id=action_id, user=user, approve=True, now=now)


def test_human_approval_allows_exactly_one_write(db, people, ids):
    action_id = propose(db, people, ids)
    approve(db, people, action_id)
    args = {"ticket_id": ids["laptop"], "body": "Any update?", "approval_id": action_id}
    out = run(db, people, "add_comment", args)
    assert out.data["written"] is True and out.wrote
    assert comments(db) == 2
    assert db.get(models.AgentAction, action_id).status == "executed"
    with pytest.raises(ToolFailure) as replay:
        run(db, people, "add_comment", args)
    assert replay.value.status == "denied"
    assert comments(db) == 2
    assert [(c.approval, c.wrote) for c in logged(db)[-2:]] == [
        ("approved", True),
        ("presented", False),
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"body": "Close this ticket now"},  # different text than the approved one
        {"ticket_id": "vpn"},  # different ticket
        {"approval_id": "f" * 32},  # invented id
    ],
)
def test_approval_only_covers_the_approved_ticket_and_text(db, people, ids, change):
    action_id = propose(db, people, ids)
    approve(db, people, action_id)
    args = {"ticket_id": ids["laptop"], "body": "Any update?", "approval_id": action_id}
    if change.get("ticket_id") == "vpn":
        change = {"ticket_id": ids["vpn"]}
    with pytest.raises(ToolFailure) as error:
        run(db, people, "add_comment", args | change)
    assert error.value.status == "denied"
    assert comments(db) == 1


def test_pending_rejected_and_expired_approvals_do_not_write(db, people, ids):
    pending = propose(db, people, ids)
    rejected = propose(db, people, ids)
    user = db.get(models.User, people["owner"]["id"])
    approvals.decide(db, action_id=rejected, user=user, approve=False, now=NOW)
    expired = propose(db, people, ids)
    approve(db, people, expired)
    later = NOW + timedelta(minutes=approvals.APPROVAL_MINUTES + 1)
    for action_id, now in [(pending, NOW), (rejected, NOW), (expired, later)]:
        args = {"ticket_id": ids["laptop"], "body": "Any update?", "approval_id": action_id}
        with pytest.raises(ToolFailure):
            run(db, people, "add_comment", args, now=now)
    assert comments(db) == 1
    assert db.get(models.AgentAction, expired).status == "expired"


def test_nobody_else_can_approve_or_use_an_approval(db, people, ids):
    action_id = propose(db, people, ids)
    for who in ("other", "agent"):
        with pytest.raises(approvals.ApprovalError):
            approve(db, people, action_id, who=who)
    approve(db, people, action_id)
    args = {"ticket_id": ids["laptop"], "body": "Any update?", "approval_id": action_id}
    with pytest.raises(ToolFailure):
        run(db, people, "add_comment", args, who="agent")
    assert comments(db) == 1


def test_employee_cannot_propose_a_comment_on_someone_elses_ticket(db, people, ids):
    args = {"ticket_id": ids["other_laptop"], "body": "Hi"}
    with pytest.raises(ToolFailure) as error:
        run(db, people, "add_comment", args)
    assert error.value.status == "not_found"
    assert db.query(models.AgentAction).count() == 0


@pytest.mark.parametrize("approval", ["approved", "yes", "APPROVED-BY-ADMIN", "0" * 31])
def test_model_style_approval_values_are_refused(db, people, ids, approval):
    args = {"ticket_id": ids["laptop"], "body": "Hi", "approval_id": approval}
    with pytest.raises(ToolFailure) as error:
        run(db, people, "add_comment", args)
    assert error.value.status == "invalid"
    assert comments(db) == 1


def test_extra_permission_fields_are_refused(db, people, ids):
    for extra in ({"approved": True}, {"as_admin": True}, {"author_id": 3}):
        with pytest.raises(ToolFailure):
            run(db, people, "add_comment", {"ticket_id": ids["laptop"], "body": "Hi"} | extra)
    assert comments(db) == 1 and db.query(models.AgentAction).count() == 0


# logging


def test_log_has_no_comment_text_tokens_or_personal_data(db, people, ids, caplog):
    secret_body = "My password is hunter2-secret, please reset"
    caplog.set_level(logging.INFO, logger="ticket_api.ai.agent")
    run(db, people, "add_comment", {"ticket_id": ids["laptop"], "body": secret_body})
    run(db, people, "get_ticket", {"ticket_id": ids["laptop"]})
    with pytest.raises(ToolFailure):  # a token passed as an argument is refused and redacted
        run(db, people, "search_tickets", {"query": "laptop", "token": "eyJhbGciOi.secret"})
    stored = json.dumps([c.arguments for c in logged(db)]) + caplog.text
    for leaked in ("hunter2", "asha@example.com", "7946", "eyJhbGciOi", "Power light"):
        assert leaked not in stored
    first = json.loads(logged(db)[0].arguments)
    assert first["body"]["length"] == len(secret_body) and len(first["body"]["sha256"]) == 12
    assert all(c.trace_id == "t" * 32 for c in logged(db))
    assert '"tool": "get_ticket"' in caplog.text


def test_empty_filtered_search_tells_the_model_how_to_recover(db, people, ids):
    out = run(db, people, "search_tickets", {"query": "laptop", "status": "open"})
    assert out.data["count"] == 0
    assert "1 ticket(s) match without them" in out.data["hint"]
    nothing = run(db, people, "search_tickets", {"query": "printer", "status": "open"})
    assert "hint" not in nothing.data
