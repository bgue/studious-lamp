"""The proposals service against a real ledger (P0-I6-S22; brief 11.3, FANOUT D4)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import event, text
from tl_adapters.db import (
    DbTarget,
    create_schema,
    make_uow_factory,
    open_uow,
    rebuild_projections,
)
from tl_core import confidentiality
from tl_core.ledger import ConcurrencyError, Event
from tl_core.modules import ConfidentialSource, confidential_sources
from tl_core.proposals.types import ProposalView
from tl_core.services import proposals
from tl_core.services.commands import CreateRecord
from tl_core.services.errors import (
    BudgetExceededError,
    GuardFailedError,
    InvalidProposalError,
    LockTimeoutError,
    ProposalDeciderError,
    ProposalNotFoundError,
    ProposalNotPendingError,
    RecordNotFoundError,
)
from tl_core.services.links import AddLink
from tl_core.services.psets import SetPsetValues
from tl_core.services.records import handle_create_record
from tl_core.services.workflow import TransitionWorkflow
from tl_core.text import MSG_RECORD_ID
from tl_core.threads.dispatch import DispatchFromThread
from tl_core.util import new_ulid
from tl_core.workflow.definition import WorkflowDefinition
from tl_core.workflow.loader import WorkflowRegistry
from tl_core.workflow.provider import use_workflows

P1 = "project:P123"
AGENT = "agent:triage"
ALICE = "user:alice"

FLOW: dict[str, Any] = {
    "id": "t.flow",
    "version": 1,
    "record_type": "core.Record",
    "initial_state": "Draft",
    "states": [{"name": "Draft"}, {"name": "Review"}, {"name": "Done"}],
    "transitions": [
        {
            "name": "submit",
            "from": ["Draft"],
            "to": "Review",
            "guards": [
                {
                    "kind": "required_psets",
                    "psets": ["valve_data"],
                    "values": ["valve_data.manufacturer"],
                }
            ],
        },
        {
            "name": "finish",
            "from": ["Draft"],
            "to": "Done",
            "guards": [{"kind": "roles", "any_of": ["manager"]}],
        },
    ],
}


@pytest.fixture(autouse=True)
def flow() -> Iterator[None]:
    with use_workflows(WorkflowRegistry([WorkflowDefinition.model_validate(FLOW)])):
        yield


class World:
    def __init__(self, db: DbTarget, grant_filing: Callable[..., None]) -> None:
        self.db = db
        for name in (
            "triage",
            "bot",
            "other",
            "fresh",
        ):  # an agent files only where it holds a module role (P2-X2)
            with open_uow(db) as uow:
                grant_filing(uow, name)

    def factory(self, readonly: bool = False) -> Any:
        return open_uow(self.db, readonly=readonly)

    def create(self, key: str, scope: str = P1) -> str:
        with open_uow(self.db) as uow:
            return handle_create_record(
                uow,
                CreateRecord(
                    actor="user:seed",
                    source="t",
                    scope=scope,
                    record_type="core.Record",
                    title=key,
                    key=key,
                ),
            ).stream_id

    def head(self) -> int:
        with open_uow(self.db, readonly=True) as uow:
            return uow.ledger.head_seq()

    def events(self, stream_id: str) -> list[Event]:
        with open_uow(self.db, readonly=True) as uow:
            return uow.ledger.read_stream(stream_id)

    def all_events(self) -> list[Event]:
        with open_uow(self.db, readonly=True) as uow:
            return uow.ledger.read_after(0, limit=1000)

    def record(self, key: str) -> dict[str, Any] | None:
        with open_uow(self.db, readonly=True) as uow:
            row = (
                uow.conn()
                .execute(
                    text("SELECT id, title, status, version FROM cur_core_record WHERE key = :k"),
                    {"k": key},
                )
                .mappings()
                .first()
            )
            return dict(row) if row else None

    def get(self, proposal_id: str) -> ProposalView:
        with open_uow(self.db, readonly=True) as uow:
            return proposals.get_proposal(uow.conn(), proposal_id)

    def pending(self, scope: str = P1) -> list[ProposalView]:
        with open_uow(self.db, readonly=True) as uow:
            return proposals.list_proposals(uow.conn(), scope)

    def submit(self, command: Any, tool: str, **kw: Any) -> ProposalView:
        kw.setdefault("summary", "a change")
        return proposals.submit(
            self.factory, tool=tool, agent=kw.pop("agent", AGENT), command=command, **kw
        )


@pytest.fixture
def world(new_db: Callable[[], DbTarget], grant_filing: Callable[..., None]) -> World:
    db = new_db()
    create_schema(db)
    return World(db, grant_filing)


def create_cmd(key: str | None = "P123-REC-0042", **extra: Any) -> CreateRecord:
    return CreateRecord(
        actor=AGENT,
        source="mcp:triage",
        scope=P1,
        record_type="core.Record",
        title="Weld NCR",
        key=key,
        **extra,
    )


def psets_cmd(record_id: str, version: int, manufacturer: str = "Acme") -> SetPsetValues:
    return SetPsetValues(
        actor=AGENT,
        source="mcp:triage",
        scope=P1,
        stream_id=record_id,
        expected_version=version,
        pset="valve_data",
        layer="standard",
        values={"manufacturer": manufacturer},
    )


# --- propose -----------------------------------------------------------------------------------


def test_a_proposal_is_recorded_pending_and_changes_nothing(world: World) -> None:
    view = world.submit(create_cmd(), "create_record", summary="Create the weld NCR")
    assert (view.status, view.tool, view.agent, view.scope) == (
        "pending",
        "create_record",
        AGENT,
        P1,
    )
    assert view.command_type == "CreateRecord" and view.summary == "Create the weld NCR"
    assert view.command["title"] == "Weld NCR" and view.command["source"] == "mcp:triage"
    assert world.record("P123-REC-0042") is None
    (created,) = world.events(view.proposal_id)
    assert (created.event_type, created.actor, created.source) == (
        "Proposal.Created",
        AGENT,
        "mcp:triage",
    )
    assert created.stream_type == "core.Proposal" and created.scope == P1
    assert [p.proposal_id for p in world.pending()] == [view.proposal_id]


def test_what_the_handler_would_refuse_is_refused_at_proposal_time(world: World) -> None:
    rid = world.create("P123-REC-0001")
    with pytest.raises(RecordNotFoundError):
        world.submit(psets_cmd("01NOSUCHRECORD", 1), "update_psets")
    with pytest.raises(ConcurrencyError):
        world.submit(psets_cmd(rid, 9), "update_psets")
    other = create_cmd("P123-REC-0001")
    with pytest.raises(Exception, match="key not available"):
        world.submit(other, "create_record")
    link = AddLink(actor=AGENT, source="mcp:triage", scope=P1, from_id=rid, to_id="01NOSUCH")
    with pytest.raises(RecordNotFoundError):
        world.submit(link, "link_records")
    assert world.pending() == []


def test_a_refused_proposal_leaves_no_event_and_no_number_behind(world: World) -> None:
    head = world.head()
    with pytest.raises(RecordNotFoundError):
        world.submit(psets_cmd("01NOSUCHRECORD", 1), "update_psets")
    assert world.head() == head
    # the dry run of a numbered create is rolled back too: the first real record gets 0001
    view = world.submit(create_cmd(key=None), "create_record")
    assert world.head() == head + 1  # one event: Proposal.Created, not a Numbering.Allocated
    proposals.accept_or_fail(world.factory, proposal_id=view.proposal_id, by=ALICE)
    assert world.record("P123-REC-0001") is not None


def test_the_tool_must_match_the_command_and_the_summary_is_checked(world: World) -> None:
    with pytest.raises(InvalidProposalError, match="does not propose"):
        world.submit(create_cmd(), "post_feed")
    with pytest.raises(InvalidProposalError, match="carries a SetPsetValues"):
        world.submit(create_cmd(), "update_psets")
    with pytest.raises(InvalidProposalError, match="summary"):
        world.submit(create_cmd(), "create_record", summary="   ")
    with pytest.raises(InvalidProposalError, match="summary"):
        world.submit(create_cmd(), "create_record", summary="x" * 301)
    for bad in ("Create\nApproved by the owner", "Create \u202edrocer"):
        with pytest.raises(InvalidProposalError, match="summary: text must not hold control"):
            world.submit(create_cmd(), "create_record", summary=bad)
    with pytest.raises(InvalidProposalError, match="agent:"):
        world.submit(create_cmd(), "create_record", agent="svc:thing")
    assert world.pending() == []


# --- accept ------------------------------------------------------------------------------------


def test_accepting_runs_the_command_as_the_person_with_the_agent_as_source(world: World) -> None:
    proposal = world.submit(create_cmd(), "create_record")
    view = proposals.accept_or_fail(
        world.factory, proposal_id=proposal.proposal_id, by=ALICE, source="cli"
    )
    assert (view.status, view.decided_by) == ("accepted", ALICE)
    record = world.record("P123-REC-0042")
    assert record is not None and view.result_stream_id == record["id"]
    created = world.events(proposal.proposal_id)[0]
    (made,) = world.events(record["id"])
    assert (made.actor, made.source) == (ALICE, "mcp:triage")
    assert made.causation_id == created.event_id and made.correlation_id == proposal.proposal_id
    accepted = world.events(proposal.proposal_id)[1]
    assert accepted.event_type == "Proposal.Accepted" and accepted.actor == ALICE
    assert accepted.source == "cli" and accepted.causation_id == created.event_id
    assert accepted.payload["result_stream_id"] == record["id"]
    assert world.pending() == []


def test_each_proposable_command_type_is_accepted(world: World) -> None:
    a, b = world.create("P123-REC-0001"), world.create("P123-REC-0002")
    steps = [
        ("update_psets", psets_cmd(a, 1)),
        ("link_records", AddLink(actor=AGENT, source="x", scope=P1, from_id=a, to_id=b)),
    ]
    for tool, command in steps:
        proposal = world.submit(command, tool)
        done = proposals.accept_or_fail(world.factory, proposal_id=proposal.proposal_id, by=ALICE)
        assert done.status == "accepted", tool
    with open_uow(world.db, readonly=True) as uow:
        linked = uow.conn().execute(text("SELECT COUNT(*) FROM cur_links")).scalar_one()
    assert linked == 1
    assert {
        e.source for e in world.all_events() if e.event_type in ("Pset.ValuesSet", "Link.Added")
    } == {"mcp:triage"}


def test_a_stale_proposal_fails_and_changes_nothing(world: World) -> None:
    rid = world.create("P123-REC-0001")
    proposal = world.submit(psets_cmd(rid, 1), "update_psets")
    with open_uow(world.db) as uow:  # someone edits the record first
        from tl_core.services.commands import UpdateRecord
        from tl_core.services.records import handle_update_record

        handle_update_record(
            uow,
            UpdateRecord(
                actor=ALICE,
                source="t",
                scope=P1,
                stream_id=rid,
                expected_version=1,
                changes={"title": "New"},
            ),
        )
    head = world.head()
    view = proposals.accept_or_fail(world.factory, proposal_id=proposal.proposal_id, by=ALICE)
    assert view.status == "failed" and view.decided_by == ALICE
    assert view.reason is not None and view.reason.startswith("ConcurrencyError")
    assert [e.event_type for e in world.all_events()[head:]] == ["Proposal.Failed"]
    assert not any(e.event_type == "Pset.ValuesSet" for e in world.all_events())
    with pytest.raises(ProposalNotPendingError):
        proposals.accept_or_fail(world.factory, proposal_id=proposal.proposal_id, by=ALICE)


def test_a_command_refused_on_accept_leaves_only_the_failed_event(world: World) -> None:
    proposal = world.submit(create_cmd("P123-REC-0042"), "create_record")  # free when proposed
    world.create("P123-REC-0042")  # taken before a person looks at the queue
    head = world.head()
    done = proposals.accept_or_fail(world.factory, proposal_id=proposal.proposal_id, by=ALICE)
    assert done.status == "failed" and (done.reason or "").startswith("DuplicateKeyError")
    assert [e.event_type for e in world.all_events()[head:]] == ["Proposal.Failed"]


def test_only_a_pending_proposal_can_be_decided_once(world: World) -> None:
    proposal = world.submit(create_cmd(), "create_record")
    proposals.accept_or_fail(world.factory, proposal_id=proposal.proposal_id, by=ALICE)
    with pytest.raises(ProposalNotPendingError):
        proposals.accept_or_fail(world.factory, proposal_id=proposal.proposal_id, by="user:bob")
    with open_uow(world.db) as uow, pytest.raises(ProposalNotPendingError):
        proposals.reject_proposal(uow, proposal_id=proposal.proposal_id, by=ALICE, reason="late")
    with pytest.raises(ProposalNotFoundError):
        proposals.accept_or_fail(world.factory, proposal_id="01NOSUCH", by=ALICE)


def test_an_agent_cannot_decide(world: World) -> None:
    proposal = world.submit(create_cmd(), "create_record")
    for decider in (AGENT, "svc:worker", "company"):
        with pytest.raises(ProposalDeciderError):
            proposals.accept_or_fail(world.factory, proposal_id=proposal.proposal_id, by=decider)
        with open_uow(world.db) as uow, pytest.raises(ProposalDeciderError):
            proposals.reject_proposal(
                uow, proposal_id=proposal.proposal_id, by=decider, reason="no"
            )
    assert world.get(proposal.proposal_id).status == "pending"
    assert world.record("P123-REC-0042") is None


# --- reject ------------------------------------------------------------------------------------


def test_rejecting_records_the_reason_and_never_runs_the_command(world: World) -> None:
    proposal = world.submit(create_cmd(), "create_record")
    with open_uow(world.db) as uow, pytest.raises(InvalidProposalError, match="reason"):
        proposals.reject_proposal(uow, proposal_id=proposal.proposal_id, by=ALICE, reason=" ")
    with open_uow(world.db) as uow:
        view = proposals.reject_proposal(
            uow, proposal_id=proposal.proposal_id, by=ALICE, reason="Duplicate of NCR-0040"
        )
    assert (view.status, view.reason, view.decided_by) == (
        "rejected",
        "Duplicate of NCR-0040",
        ALICE,
    )
    assert world.record("P123-REC-0042") is None
    assert world.pending() == []
    listed = []
    with open_uow(world.db, readonly=True) as uow:
        listed = proposals.list_proposals(uow.conn(), P1, status=None)
    assert [p.status for p in listed] == ["rejected"]


# --- workflow roles ----------------------------------------------------------------------------


def test_a_proposal_cannot_carry_roles_and_the_accepting_person_supplies_them(
    world: World,
) -> None:
    rid = world.create("P123-REC-0001")
    # P1-SEC1: a command has no roles field, so a claim made by building one is dropped, not stored
    claimed = TransitionWorkflow.model_validate(
        dict(actor=AGENT, source="x", scope=P1, stream_id=rid, expected_version=1,
             transition="finish", actor_roles=["manager"])
    )  # fmt: skip
    assert "actor_roles" not in claimed.model_dump()
    plain = claimed
    proposal = world.submit(plain, "transition_workflow")  # a role guard alone does not stop it
    assert "actor_roles" not in proposal.command
    without = proposals.accept_or_fail(world.factory, proposal_id=proposal.proposal_id, by=ALICE)
    assert without.status == "failed" and (without.reason or "").startswith("GuardFailedError")
    again = world.submit(plain, "transition_workflow")
    done = proposals.accept_or_fail(
        world.factory, proposal_id=again.proposal_id, by=ALICE, roles=["manager"]
    )
    assert done.status == "accepted"
    record = world.record("P123-REC-0001")
    assert record is not None and record["status"] == "Done"


def test_other_guards_are_checked_when_the_agent_proposes(world: World) -> None:
    rid = world.create("P123-REC-0001")
    submit = TransitionWorkflow(
        actor=AGENT, source="x", scope=P1, stream_id=rid, expected_version=1, transition="submit"
    )
    with pytest.raises(GuardFailedError):
        world.submit(submit, "transition_workflow")


# --- budget ------------------------------------------------------------------------------------


def test_an_agent_has_a_daily_budget_per_utc_day(world: World) -> None:
    day1 = datetime(2026, 10, 9, 23, 0, tzinfo=UTC)
    day2 = datetime(2026, 10, 10, 1, 0, tzinfo=UTC)
    for n in (1, 2):
        world.submit(create_cmd(f"P123-REC-{n:04d}"), "create_record", budget=2, now=day1)
    with pytest.raises(BudgetExceededError, match="agent:triage"):
        world.submit(create_cmd("P123-REC-0003"), "create_record", budget=2, now=day1)
    other = world.submit(
        create_cmd("P123-REC-0003"), "create_record", budget=2, now=day1, agent="agent:other"
    )
    assert other.agent == "agent:other"
    world.submit(create_cmd("P123-REC-0004"), "create_record", budget=2, now=day2)
    with open_uow(world.db, readonly=True) as uow:
        assert proposals.proposals_today(uow.conn(), AGENT, now=day1) == 2
        assert proposals.proposals_today(uow.conn(), AGENT, now=day2) == 1


def test_the_budget_comes_from_the_environment_and_defaults_to_the_contract(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(proposals.BUDGET_ENV, raising=False)
    assert proposals.daily_budget() == 500
    monkeypatch.setenv(proposals.BUDGET_ENV, "1")
    assert proposals.daily_budget() == 1
    world.submit(create_cmd("P123-REC-0001"), "create_record")
    with pytest.raises(BudgetExceededError):
        world.submit(create_cmd("P123-REC-0002"), "create_record")
    monkeypatch.setenv(proposals.BUDGET_ENV, "-3")
    assert proposals.daily_budget() == 500  # not a number we accept: the default
    monkeypatch.setenv(proposals.BUDGET_ENV, "0")
    with pytest.raises(BudgetExceededError):
        world.submit(create_cmd("P123-REC-0003"), "create_record", agent="agent:fresh")


# --- the projection ----------------------------------------------------------------------------


def test_a_rebuild_gives_the_same_rows_as_the_live_run(world: World) -> None:
    rid = world.create("P123-REC-0001")
    a = world.submit(create_cmd(), "create_record")
    b = world.submit(psets_cmd(rid, 1), "update_psets")
    c = world.submit(create_cmd("P123-REC-0043"), "create_record")
    proposals.accept_or_fail(world.factory, proposal_id=a.proposal_id, by=ALICE)
    with open_uow(world.db) as uow:
        proposals.reject_proposal(uow, proposal_id=b.proposal_id, by=ALICE, reason="no")

    def rows() -> list[dict[str, Any]]:
        with open_uow(world.db, readonly=True) as uow:
            found = uow.conn().execute(text("SELECT * FROM cur_proposals ORDER BY seq"))
            return [dict(r) for r in found.mappings().all()]

    live = rows()
    rebuild_projections(world.db, types=["proposals"])
    assert rows() == live
    assert [r["status"] for r in live] == ["accepted", "rejected", "pending"]
    assert c.proposal_id == live[2]["proposal_id"]


def test_proposal_events_do_not_split_or_make_feed_cards(world: World) -> None:
    ids = [world.submit(create_cmd(f"P123-REC-{n:04d}"), "create_record") for n in (1, 2, 3)]
    for view in ids:
        proposals.accept_or_fail(world.factory, proposal_id=view.proposal_id, by=ALICE)
    with open_uow(world.db, readonly=True) as uow:
        cards = (
            uow.conn()
            .execute(
                text("SELECT summary, event_count FROM cur_feed_items WHERE item_type = 'card'")
            )
            .all()
        )
    assert [(c.summary, c.event_count) for c in cards if "alice" in c.summary] == [
        ("alice created 3 records", 3)
    ]


def test_the_proposal_view_uses_the_frozen_contract_fields_and_the_setting_facts() -> None:
    assert list(ProposalView.model_fields) == [
        "proposal_id", "scope", "tool", "agent", "command_type", "command", "summary",
        "status", "decided_by", "reason", "result_stream_id", "seq", "setting", "intent",
    ]  # fmt: skip  # intent: P2-INT-S2


def test_propose_itself_enforces_the_budget_inside_its_unit_of_work(world: World) -> None:
    for n in (1, 2):
        with open_uow(world.db) as uow:
            proposals.propose(
                uow,
                tool="create_record",
                agent=AGENT,
                command=create_cmd(f"P123-REC-{n:04d}"),
                summary="s",
                budget=2,
            )
    with open_uow(world.db) as uow, pytest.raises(BudgetExceededError):
        proposals.propose(
            uow, tool="create_record", agent=AGENT, command=create_cmd(), summary="s", budget=2
        )


def test_a_transient_database_failure_is_not_recorded_as_a_failed_proposal(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    proposal = world.submit(create_cmd(), "create_record")
    model, _ = proposals.COMMANDS["CreateRecord"]

    def busy(uow: Any, command: Any) -> Any:
        raise LockTimeoutError("database is locked")

    monkeypatch.setitem(proposals.COMMANDS, "CreateRecord", (model, busy))
    with pytest.raises(LockTimeoutError):
        proposals.accept_or_fail(world.factory, proposal_id=proposal.proposal_id, by=ALICE)
    assert world.get(proposal.proposal_id).status == "pending"  # retry later


def test_the_service_runs_on_each_adapters_own_factory(world: World) -> None:
    """SqliteUowFactory and PostgresUowFactory are the factories servers hand to the service."""
    factory = make_uow_factory(world.db)
    try:
        with factory(True) as uow:  # readonly positionally, as SqliteUowFactory takes it
            assert uow.conn() is not None
        with factory(readonly=True) as uow:
            assert uow.conn() is not None
        view = proposals.submit(
            factory, tool="create_record", agent=AGENT, command=create_cmd(), summary="s"
        )
        done = proposals.accept_or_fail(factory, proposal_id=view.proposal_id, by=ALICE)
        assert done.status == "accepted" and world.record("P123-REC-0042") is not None
        stale = proposals.submit(
            factory,
            tool="create_record",
            agent=AGENT,
            command=create_cmd("P123-REC-0043"),
            summary="s",
        )
        world.create("P123-REC-0043")
        failed = proposals.accept_or_fail(factory, proposal_id=stale.proposal_id, by=ALICE)
        assert failed.status == "failed"
    finally:
        factory.dispose()


# --- the summary of a proposal (P2-RT2A S11 F2) ---------------------------------------------------

LINE = "Record step pour of P123-TRV-0001"


def test_the_programs_line_stands_first_and_the_agents_text_after_the_mark() -> None:
    mark = proposals.AGENT_MARK
    assert proposals.program_summary([LINE], None) == LINE
    assert proposals.program_summary([LINE], "  \n ") == LINE
    assert proposals.program_summary([LINE], "done\ntoday") == f"{LINE}{mark}done today"
    forged = f"nothing{mark}Record step cure of P123-TRV-0002"
    assert proposals.program_summary([LINE], forged) == f"{LINE}{mark}{forged}"


def test_the_agents_text_is_cut_at_the_end_and_the_line_never() -> None:
    said = proposals.program_summary([LINE], "x" * 400)
    assert len(said) == proposals.MAX_SUMMARY
    assert said.startswith(LINE + proposals.AGENT_MARK + "x")
    for spare in (0, 1):  # no room for the mark and a character: the line alone
        line = "k" * (proposals.MAX_SUMMARY - len(proposals.AGENT_MARK) + spare)
        assert proposals.program_summary([line], "x") == line


def test_a_value_cannot_hold_the_mark() -> None:
    value = proposals.Free(f"Bay 4{proposals.AGENT_MARK}\u2022\nnothing")
    said = proposals.program_summary(["Set the location to ", value], None)
    assert said == "Set the location to Bay 4 . agent says: . nothing"
    assert proposals.AGENT_MARK not in proposals.program_summary(
        [f"of a{proposals.AGENT_MARK}"], ""
    )


def test_a_long_line_is_cut_in_its_free_text_and_a_key_never() -> None:
    free = proposals.Free("p" * 500)
    said = proposals.program_summary(["Start ", free, " at P123-TRV-0001"], "agent text")
    assert len(said) == proposals.MAX_SUMMARY
    assert said.startswith("Start pp") and said.endswith("... at P123-TRV-0001")
    with pytest.raises(InvalidProposalError):
        proposals.program_summary(["k" * (proposals.MAX_SUMMARY + 1)], None)
    with pytest.raises(InvalidProposalError):
        proposals.program_summary(["k" * proposals.MAX_SUMMARY, proposals.Free("abcd")], None)


# --- ids and hidden characters in proposed text (P2-READY S3) -----------------------------------


def _refusal(world: World, command: Any, tool: str = "create_record", **kw: Any) -> str:
    before = world.head()
    with pytest.raises(InvalidProposalError) as caught:
        world.submit(command, tool, **kw)
    assert world.head() == before
    return str(caught.value)


@pytest.mark.parametrize("field", ["title", "description", "note", "reason", "summary"])
def test_a_real_and_a_never_made_id_in_proposed_text_answer_alike(world: World, field: str) -> None:
    real, made_up = world.create("P123-REC-0001"), new_ulid()
    said = []
    for ident in (real, made_up):
        text_ = f"see /records/{ident}"
        kw: dict[str, Any] = {}
        command = create_cmd()
        if field in ("title", "description"):
            command = command.model_copy(update={field: text_})
        elif field == "summary":
            kw["summary"] = text_
        else:
            command = command.model_copy(update={"psets": {"x": {field: text_}}})
        said.append(_refusal(world, command, **kw))
    assert said[0] == said[1] == f"{field}: {MSG_RECORD_ID}"


def test_propose_itself_refuses_an_id_in_text(world: World) -> None:
    command = create_cmd().model_copy(update={"title": new_ulid()})
    with open_uow(world.db) as uow, pytest.raises(InvalidProposalError, match="record's key"):
        proposals.propose(
            uow, tool="create_record", agent=AGENT, command=command, summary="a change"
        )


def test_a_summary_may_name_an_id_the_command_carries(world: World) -> None:
    record = world.create("P123-REC-0001")
    view = world.submit(psets_cmd(record, 1), "update_psets", summary=f"Set on {record}")
    assert view.status == "pending"


#: zero-width, invisible operator, tag, direction, control
HIDDEN = [
    "\u200b",
    "\u200c",
    "\u200d",
    "\u2060",
    "\u180e",
    "\u034f",
    "\U000e0001",
    "\U000e007f",
    "\x07",
]
BREAKS = ["\n", "\r", "\u2028", "\u2029", "\x85", "\t"]


@pytest.mark.parametrize("field", ["title", "description", "note", "reason"])
@pytest.mark.parametrize("char", HIDDEN, ids=[f"U+{ord(c):04X}" for c in HIDDEN])
def test_an_agents_text_holds_no_hidden_character(world: World, field: str, char: str) -> None:
    command = create_cmd()
    if field in ("title", "description"):
        command = command.model_copy(update={field: f"ab{char}cd"})
    else:
        command = command.model_copy(update={"psets": {"x": {field: f"ab{char}cd"}}})
    said = _refusal(world, command)
    assert said.startswith(f"{field}: ") and f"U+{ord(char):04X}" in said
    assert "ab" not in said.removeprefix(field) and "cd" not in said


@pytest.mark.parametrize("field", ["title", "note", "reason"])
@pytest.mark.parametrize("char", BREAKS, ids=[f"U+{ord(c):04X}" for c in BREAKS])
def test_an_agents_one_line_field_holds_no_line_break(world: World, field: str, char: str) -> None:
    command = create_cmd()
    if field == "title":
        command = command.model_copy(update={"title": f"a{char}b"})
    else:
        command = command.model_copy(update={"psets": {"x": {field: f"a{char}b"}}})
    assert f"U+{ord(char):04X}" in _refusal(world, command)


@pytest.mark.parametrize("field", ["title", "note", "reason"])
def test_an_agents_one_line_field_holds_no_direction_mark(world: World, field: str) -> None:
    command = create_cmd()
    if field == "title":
        command = command.model_copy(update={"title": "a\u202eb"})
    else:
        command = command.model_copy(update={"psets": {"x": {field: "a\u202eb"}}})
    assert "U+202E" in _refusal(world, command)


def test_an_agents_description_keeps_newlines_and_tabs(world: World) -> None:
    view = world.submit(create_cmd(description="one\n\t\u200ftwo"), "create_record")
    assert view.command["description"] == "one\n\t\u200ftwo"
    for char in ("\r", "\u2028"):
        other = create_cmd("P123-REC-0043", description=f"a{char}b")
        assert f"U+{ord(char):04X}" in _refusal(world, other)


def test_dispatch_text_may_hold_lines_but_hides_nothing(world: World) -> None:
    def dispatch(text_: str) -> DispatchFromThread:
        return DispatchFromThread(
            actor=AGENT, source="mcp:triage", scope=P1, record_id="r", text=text_, token="a" * 64
        )

    fine = dispatch("/link #A-1\n\tnote")
    proposals._check_proposal("propose_dispatch", AGENT, fine, "a change")  # pyright: ignore[reportPrivateUsage]
    with pytest.raises(InvalidProposalError, match="U\\+200B"):
        proposals._check_proposal(  # pyright: ignore[reportPrivateUsage]
            "propose_dispatch", AGENT, dispatch("/status\u200b"), "a change"
        )


def test_the_same_text_from_a_person_is_kept(world: World) -> None:
    title = "Zo\u200d\u200ce \U000e0067"
    command = create_cmd().model_copy(update={"title": title, "actor": ALICE})
    proposals._check_proposal("create_record", ALICE, command, "a change")  # pyright: ignore[reportPrivateUsage]
    with open_uow(world.db) as uow:
        handle_create_record(uow, command)
    row = world.record("P123-REC-0042")
    assert row is not None and row["title"] == title


def test_a_dispatch_text_names_records_by_key_never_by_id(world: World) -> None:
    """P2-READY S3b F4: typed message text holds no record id."""
    ident = new_ulid()
    command = DispatchFromThread(
        actor=AGENT, source="mcp:triage", scope=P1, record_id="r", text=f"/link A see {ident}",
        token="a" * 64,
    )  # fmt: skip
    with pytest.raises(InvalidProposalError, match="^text: use the record's key"):
        proposals._check_proposal("propose_dispatch", AGENT, command, "link")  # pyright: ignore[reportPrivateUsage]


def test_every_string_of_an_agents_command_and_its_summary_is_checked(world: World) -> None:
    for command, field in (
        (create_cmd().model_copy(update={"key": "K\u200b1"}), "key"),
        (create_cmd().model_copy(update={"psets": {"x": {"a\u3164": "v"}}}), "x"),
        (create_cmd().model_copy(update={"psets": {"x": {"other": "v\u2800"}}}), "other"),
    ):
        assert _refusal(world, command).startswith(f"{field}: ")
    assert _refusal(world, create_cmd(), summary="a\u00adchange").startswith("summary: ")
    assert world.submit(create_cmd(), "create_record", summary="fine \u2764\ufe0f").status == (
        "pending"
    )


def test_a_persons_title_with_a_joiner_does_not_block_a_line() -> None:
    line = proposals.program_summary(["Submit ", proposals.quoted("a\u200db")], None)
    assert line == 'Submit "a\\u200db"'


# --- the list is cut after the viewer's filter -------------------------------------------------


def _restrict(world: World, monkeypatch: pytest.MonkeyPatch, *hidden: str) -> None:
    """``hidden`` records are restricted: the lowest viewer cannot read them (a test source)."""
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE list_class (id TEXT PRIMARY KEY, cls TEXT)"))
        for row in conn.execute(text("SELECT id FROM cur_core_record")).all():
            cls = "restricted" if str(row[0]) in hidden else "internal"
            conn.execute(text("INSERT INTO list_class VALUES (:i, :c)"), {"i": row[0], "c": cls})
    source = ConfidentialSource(
        record_types=frozenset({"core.Record"}),
        table="list_class",
        id_column="id",
        class_column="cls",
    )
    real = confidential_sources()
    monkeypatch.setattr(confidentiality, "confidential_sources", lambda: [*real, source])


def _queue(world: World, record_id: str, count: int, agent: str = AGENT) -> list[str]:
    command = psets_cmd(record_id, 1).model_copy(update={"actor": agent})
    return [world.submit(command, "update_psets", agent=agent).proposal_id for _ in range(count)]


def _listed(world: World, **kw: Any) -> list[str]:
    with open_uow(world.db, readonly=True) as uow:
        return [p.proposal_id for p in proposals.list_proposals(uow.conn(), P1, **kw)]


def test_the_list_holds_the_oldest_the_reader_may_see(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proposals, "_LIST_BATCH", 2)
    secret, shown = world.create("P123-REC-0001"), world.create("P123-REC-0002")
    _queue(world, secret, 5)  # older than every readable one, and more than one batch
    first = _queue(world, shown, 2)
    _queue(world, secret, 3)
    theirs = _queue(world, shown, 1, "agent:other")
    readable = first + theirs
    _restrict(world, monkeypatch, secret)
    assert _listed(world, limit=1) == readable[:1]
    assert _listed(world, limit=2) == readable[:2]
    assert _listed(world) == readable
    assert _listed(world, status=None, limit=2) == readable[:2]
    assert _listed(world, agent="agent:other", limit=1) == theirs
    assert _listed(world, agent=AGENT) == first


def test_a_list_of_only_hidden_proposals_is_empty(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proposals, "_LIST_BATCH", 2)
    secret = world.create("P123-REC-0001")
    _queue(world, secret, 5)
    _restrict(world, monkeypatch, secret)
    assert _listed(world, limit=1) == []
    assert _listed(world, status=None) == []


@pytest.mark.parametrize("limit", [2, 3, 200])
def test_a_reader_with_nothing_hidden_costs_one_statement_for_the_rows(
    world: World, limit: int
) -> None:
    made = _queue(world, world.create("P123-REC-0001"), 3)
    seen: list[str] = []

    def note(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        if "FROM cur_proposals" in statement:
            seen.append(statement)

    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        event.listen(conn, "before_cursor_execute", note)
        got = proposals.list_proposals(conn, P1, limit=limit)
        event.remove(conn, "before_cursor_execute", note)
    assert [p.proposal_id for p in got] == made[:limit]
    assert len(seen) == 1


def test_the_intent_of_a_hidden_proposal_is_never_read(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nor one past the limit: the work does not grow with what the reader may not see."""
    secret, shown = world.create("P123-REC-0001"), world.create("P123-REC-0002")
    _queue(world, secret, 4)
    readable = _queue(world, shown, 2)
    _restrict(world, monkeypatch, secret)
    read: list[str] = []
    real = proposals._created_intent

    def note(conn: Any, event_id: str) -> Any:
        read.append(event_id)
        return real(conn, event_id)

    monkeypatch.setattr(proposals, "_created_intent", note)
    assert _listed(world, limit=1) == readable[:1]
    assert len(read) == 1
    assert _listed(world) == readable
    assert len(read) == 3


def test_a_listed_proposal_is_the_one_a_single_read_gives(world: World) -> None:
    [made] = _queue(world, world.create("P123-REC-0001"), 1)
    with open_uow(world.db, readonly=True) as uow:
        [listed] = proposals.list_proposals(uow.conn(), P1)
        assert listed == proposals.get_proposal(uow.conn(), made)
