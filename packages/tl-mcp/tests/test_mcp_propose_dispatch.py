"""propose_dispatch: an agent proposes a slash command; a person's acceptance runs it (ADR-0018)."""

from __future__ import annotations

from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from tl_api.thread_runner import thread_runner
from tl_core import settings
from tl_core.auth import accounts
from tl_core.auth.queries import find_account
from tl_core.proposals.types import ProposalView
from tl_core.services import proposals
from tl_core.services.commands import UpdateRecord
from tl_core.services.errors import ProposalAccessError
from tl_core.services.proposals import AGENT_MARK
from tl_core.services.records import handle_update_record
from tl_testkit.mcp.mcp_harness import ACTOR, SCOPE, McpHarness

ALICE = "user:alice"


def switch_on(env: McpHarness) -> None:
    """Threads on for records, and the accounts the runner reads what an actor holds from."""
    with env.factory(False) as uow:
        for name, kind in (("triage", "agent"), ("alice", "person")):
            if find_account(uow.conn(), username=name) is not None:
                continue  # the harness made the agent's account on its first filing
            accounts.create_account(
                uow,
                username=name,
                display_name=name,
                kind=kind,  # type: ignore[arg-type]
                roles=["user"],
                password=None,
                by="user:a",
            )
        for key, value in (("threads.enabled", True), ("threads.enabled_types", ["core.Record"])):
            settings.set_setting(
                uow, key=key, layer="company", value=value, actor="user:a", source="test"
            )


def events(env: McpHarness, event_type: str) -> list[Any]:
    with env.factory(True) as uow:
        return [e for e in uow.ledger.read_after(0, limit=1000) if e.event_type == event_type]


def accept(env: McpHarness, proposal_id: str) -> ProposalView:
    return proposals.accept_or_fail(
        env.factory,
        proposal_id=proposal_id,
        by=ALICE,
        holds=lambda level: level == "user",
        runner=thread_runner(),
    )


def test_the_proposal_is_pending_and_nothing_ran(env: McpHarness) -> None:
    switch_on(env)
    rid = env.create_record("P123-REC-0001").stream_id
    other = env.create_record("P123-REC-0002").stream_id
    out = env.structured(
        "propose_dispatch", record="P123-REC-0001", scope=SCOPE, text="/link P123-REC-0002"
    )
    proposal = out["proposal"]
    assert (proposal["status"], proposal["tool"], proposal["agent"]) == (
        "pending",
        "propose_dispatch",
        ACTOR,
    )
    assert proposal["command_type"] == "DispatchFromThread"
    assert (
        proposal["command"]["record_id"] == rid
        and proposal["command"]["text"] == "/link P123-REC-0002"
    )
    assert len(proposal["command"]["token"]) == 64
    assert "Nothing has changed yet" in out["message"]
    assert events(env, "Thread.MessagePosted") == [] and events(env, "Link.Added") == []
    assert other


def test_the_automatic_summary_of_a_message_is_one_plain_line(env: McpHarness) -> None:
    switch_on(env)
    env.create_record("P123-REC-0001")
    env.create_record("P123-REC-0002")
    text = "/link P123-REC-0002\n\u05d0\u200f (W-1)"
    out = env.structured("propose_dispatch", record="P123-REC-0001", scope=SCOPE, text=text)
    assert out["proposal"]["summary"].endswith(
        ': "/link P123-REC-0002", note "\u05d0\\u200f (W-1)"'
    )
    assert out["proposal"]["command"]["text"] == text


def test_a_person_accepting_runs_the_dispatch_as_the_person_on_the_agents_suggestion(
    env: McpHarness,
) -> None:
    switch_on(env)
    rid = env.create_record("P123-REC-0001").stream_id
    other = env.create_record("P123-REC-0002").stream_id
    out = env.structured("propose_dispatch", record=rid, text="/link P123-REC-0002")
    done = accept(env, out["proposal"]["proposal_id"])
    assert done.status == "accepted"
    (link,) = events(env, "Link.Added")
    assert (link.actor, link.source) == (ALICE, f"thread:{rid}")
    assert (link.payload["from_ref"], link.payload["to_ref"]) == (rid, other)
    (message,) = events(env, "Thread.MessagePosted")
    assert (message.actor, message.payload["kind"]) == (ALICE, "dispatch")
    (dispatched,) = events(env, "Thread.Dispatched")
    assert dispatched.payload["verb"] == "link"


def test_a_record_that_changed_since_fails_the_proposal(env: McpHarness) -> None:
    switch_on(env)
    rid = env.create_record("P123-REC-0001").stream_id
    env.create_record("P123-REC-0002")
    out = env.structured("propose_dispatch", record=rid, text="/link P123-REC-0002")
    with env.factory(False) as uow:
        handle_update_record(
            uow,
            UpdateRecord(
                actor="u",
                source="t",
                scope=SCOPE,
                stream_id=rid,
                expected_version=1,
                changes={"title": "changed"},
            ),
        )
    done = accept(env, out["proposal"]["proposal_id"])
    assert done.status == "failed" and "DispatchStaleError" in (done.reason or "")
    assert events(env, "Link.Added") == []


def test_a_plan_with_problems_or_a_plain_message_is_refused_at_once(env: McpHarness) -> None:
    switch_on(env)
    rid = env.create_record("P123-REC-0001").stream_id
    for text, why in (
        ("/link NOPE-1", "no record .NOPE-1."),
        ("/assign @x W1", "not available"),
        ("hello", "plain message"),
        ("/link", "needs at least one"),
    ):
        with pytest.raises(ToolError, match=why):
            env.call("propose_dispatch", record=rid, text=text)
    assert [e for e in events(env, "Proposal.Created")] == []


def test_the_setting_none_refuses_the_tool_and_threads_off_refuses_it_too(env: McpHarness) -> None:
    rid = env.create_record("P123-REC-0001").stream_id
    env.create_record("P123-REC-0002")
    with pytest.raises(ToolError, match="threads are not switched on"):
        env.call("propose_dispatch", record=rid, text="/link P123-REC-0002")
    switch_on(env)
    with env.factory(False) as uow:
        settings.set_setting(
            uow,
            key="threads.agents.can_dispatch",
            layer="company",
            value="none",
            actor="user:a",
            source="test",
            reason="test",
        )
    with pytest.raises(ToolError, match="agents may not propose"):
        env.call("propose_dispatch", record=rid, text="/link P123-REC-0002")


def test_a_person_without_the_roles_cannot_accept(env: McpHarness) -> None:
    switch_on(env)
    rid = env.create_record("P123-REC-0001").stream_id
    env.create_record("P123-REC-0002")
    out = env.structured("propose_dispatch", record=rid, text="/link P123-REC-0002")
    with env.factory(False) as uow:
        settings.set_setting(
            uow,
            key="threads.dispatch.roles",
            layer="company",
            value=["admin"],
            actor="user:a",
            source="test",
        )
    with pytest.raises(ProposalAccessError):  # refused, and the proposal waits for an admin (N1)
        accept(env, out["proposal"]["proposal_id"])
    with env.factory(True) as uow:
        shown = proposals.get_proposal(uow.conn(), out["proposal"]["proposal_id"])
    assert shown.status == "pending"


def test_a_misleading_text_stands_after_the_whole_dispatch(env: McpHarness) -> None:
    switch_on(env)
    env.create_record("P123-REC-0001")
    env.create_record("P123-REC-0002")
    out = env.structured(
        "propose_dispatch",
        record="P123-REC-0001",
        scope=SCOPE,
        text="/link P123-REC-0002",
        summary="Just a note",
    )
    assert out["proposal"]["summary"] == (
        f'Dispatch on P123-REC-0001: "/link P123-REC-0002"{AGENT_MARK}Just a note'
    )


def test_a_dispatch_shows_its_whole_command_line_and_the_note_apart(env: McpHarness) -> None:
    switch_on(env)
    env.create_record("P123-REC-0001")
    env.create_record("P123-REC-0002")
    long_key = "P123-REC-" + "9" * 180
    env.create_record(long_key)

    def said(text: str) -> str:
        out = env.structured("propose_dispatch", record="P123-REC-0001", scope=SCOPE, text=text)
        return out["proposal"]["summary"]

    assert said("/link P123-REC-0002\nSee the \u202ephoto") == (
        'Dispatch on P123-REC-0001: "/link P123-REC-0002", note "See the \\u202ephoto"'
    )
    assert said(f"/link {long_key}\n{'n' * 400}").startswith(
        f'Dispatch on P123-REC-0001: "/link {long_key}", note "nnn'
    )


def test_a_command_line_too_long_to_show_whole_is_refused_not_cut(env: McpHarness) -> None:
    switch_on(env)
    env.create_record("P123-REC-0001")
    line = "/remind +2d " + "look at the weld again " * 13
    assert len(line) > 260
    with pytest.raises(ToolError, match="does not fit"):
        env.call("propose_dispatch", record="P123-REC-0001", scope=SCOPE, text=line)
