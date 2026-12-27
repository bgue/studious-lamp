"""P2-REQ1-C2: a constraint changes through its own commands only (ADR-0010, ADR-0024).

``core.Constraint`` is a core type whose workflow has no guards, so a generic command would end a
hold with no constraint event, no word check and no suppress hash. Every test here runs on both
databases, with the world class of ``test_constraint_commands``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import as_target, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.constraints import open_blocking
from tl_core.integration.contract import Problem, RecordRef
from tl_core.modules import require_generic, require_generic_command
from tl_core.services import proposals
from tl_core.services.commands import CreateRecord, UpdateRecord, VoidRecord
from tl_core.services.errors import (
    GuardFailedError,
    RecordNotFoundError,
    ServiceError,
    UnsupportedRecordTypeError,
)
from tl_core.services.links import (
    AddLink,
    RetractLink,
    handle_add_link,
    handle_retract_link,
)
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import handle_create_record, handle_update_record, handle_void_record
from tl_core.services.workflow import (
    TransitionWorkflow,
    handle_transition_workflow,
    workflow_status,
)
from tl_core.threads.contract import DispatchContext, ParsedDispatch, StatusArgs
from tl_core.threads.targets.status import StatusTarget
from tl_testkit.accept import c2_checks as c2
from tl_testkit.awp.awp_world import SCOPE, hidden_record

UNKNOWN = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
KINDS = ("check", "rule", "manual")
ACTORS = ("user", "waiver", "ada")  # ada holds the admin role
ATTEMPTS = ("withdraw", "clear", "assign", "UpdateRecord", "VoidRecord", "SetPsetValues")


def text_of(command: str) -> str:
    return (
        f"{command} cannot change a core.Constraint record: it changes through the constraint "
        "commands"
    )


@pytest.fixture
def w(db: str | Path) -> c2.C2:
    """The people of ``c2.build``, on either database (``build`` itself takes a file only)."""
    world = c2.C2(as_target(str(db)))
    world.people()
    world.editions()
    world.person("user", ("user",))
    world.person("controller", ("document_controller",))
    world.person("waiver", ("user",))
    account = world.scalar("SELECT account_id FROM cur_account WHERE username = 'waiver'")
    grant = GrantModuleRole(
        actor="user:ada",
        source="test",
        account_id=account,
        project=SCOPE,
        module="*",
        role="superuser",  # holds core.constraint.waive, the word a waive needs
        reason="test",
    )
    with open_uow(world.db) as uow:
        grant_module_role(uow, grant)
    return world


def make(w: c2.C2, iwp: str, kind: str) -> str:
    if kind == "manual":
        return str(w.raise_(iwp).stream_id)
    extra: dict[str, Any] = {"check_name": "c2", "facts_hash": c2.H1} if kind == "check" else {}
    return str(w.modraise(iwp, kind, severity="blocking", **extra).constraint_id)


def common(w: c2.C2, who: str, record: str) -> dict[str, Any]:
    return dict(
        actor=f"user:{who}",
        source="test",
        scope=SCOPE,
        stream_id=record,
        expected_version=w.version(record) if record != UNKNOWN else 1,
    )


def attempt(w: c2.C2, who: str, what: str, record: str) -> None:
    fields = common(w, who, record)
    with open_uow(w.db) as uow, cf.use_viewer(cf.viewer_for_actor(uow.conn(), fields["actor"])):
        if what == "UpdateRecord":
            handle_update_record(uow, UpdateRecord(**fields, changes={"title": "x"}))
        elif what == "VoidRecord":
            handle_void_record(uow, VoidRecord(**fields, reason="x"))
        elif what == "SetPsetValues":
            handle_set_pset_values(
                uow,
                SetPsetValues(**fields, pset="valve_data", layer="standard", values={"a": 1}),
            )
        else:
            handle_transition_workflow(
                uow, TransitionWorkflow(**fields, transition=what, reason="x")
            )


def events(w: c2.C2) -> int:
    return int(w.scalar("SELECT COUNT(*) FROM events"))


@pytest.mark.parametrize("kind", KINDS)
def test_generic_commands_refused_and_the_hold_stays(w: c2.C2, kind: str) -> None:
    iwp = c2.iwp_in_check(w)
    cid = make(w, iwp, kind)
    before = (events(w), w.state(cid), w.version(cid))
    for who in ACTORS:
        for what in ATTEMPTS:
            command = what if what[0].isupper() else "TransitionWorkflow"
            with pytest.raises(UnsupportedRecordTypeError) as refused:
                attempt(w, who, what, cid)
            assert str(refused.value) == text_of(command), (who, what)
    assert (events(w), w.state(cid), w.version(cid)) == before
    assert w.scalar("SELECT COUNT(*) FROM cur_core_record WHERE id = :i AND voided", i=cid) == 0
    with open_uow(w.db, readonly=True) as uow:
        assert len(open_blocking(uow.conn(), iwp, "ready")) == 1
    with pytest.raises(GuardFailedError):
        w.move(iwp, "ready")


@pytest.mark.parametrize("what", ATTEMPTS)
def test_hidden_constraint_answers_as_an_unknown_id(w: c2.C2, what: str) -> None:
    secret = hidden_record(w)
    made = w.raise_(secret, severity="advisory", who="controller", owner="user:controller")
    seen: list[tuple[type, str]] = []
    for record in (made.stream_id, UNKNOWN):
        fields = dict(common(w, "user", UNKNOWN), stream_id=record)
        with pytest.raises(ServiceError) as refused, open_uow(w.db) as uow:
            with cf.use_viewer(c2.VIEWERS["user"]):
                if what == "UpdateRecord":
                    handle_update_record(uow, UpdateRecord(**fields, changes={"title": "x"}))
                elif what == "VoidRecord":
                    handle_void_record(uow, VoidRecord(**fields, reason="x"))
                elif what == "SetPsetValues":
                    handle_set_pset_values(
                        uow,
                        SetPsetValues(
                            **fields, pset="valve_data", layer="standard", values={"a": 1}
                        ),
                    )
                else:
                    handle_transition_workflow(uow, TransitionWorkflow(**fields, transition=what))
        seen.append((type(refused.value), str(refused.value).replace(record, "X")))
    assert seen[0] == seen[1]
    assert seen[0][0] is RecordNotFoundError


def test_the_hidden_check_comes_before_the_type_refusal(w: c2.C2) -> None:
    secret = hidden_record(w)
    made = w.raise_(secret, severity="advisory", who="controller", owner="user:controller")
    with open_uow(w.db, readonly=True) as uow, cf.use_viewer(c2.VIEWERS["user"]):
        with pytest.raises(RecordNotFoundError):
            require_generic(uow.conn(), "core.Constraint", "VoidRecord", made.stream_id)
    with open_uow(w.db, readonly=True) as uow, cf.use_viewer(c2.VIEWERS["controller"]):
        with pytest.raises(UnsupportedRecordTypeError):
            require_generic(uow.conn(), "core.Constraint", "VoidRecord", made.stream_id)


def test_create_record_cannot_make_a_constraint(w: c2.C2) -> None:
    before = events(w)
    cmd = CreateRecord(
        actor="user:ada",
        source="test",
        scope=SCOPE,
        record_type="core.Constraint",
        key="X-1",
        title="x",
    )
    with pytest.raises(ServiceError), open_uow(w.db) as uow:
        handle_create_record(uow, cmd)
    assert events(w) == before


def test_the_constraint_commands_still_move_it(w: c2.C2) -> None:
    iwp = c2.iwp_in_check(w)
    assigned, cleared, gone = (make(w, iwp, "manual") for _ in range(3))
    w.run("user", "AssignConstraint", constraint=assigned, owner="user:controller")
    w.run("user", "ClearConstraint", constraint=cleared, reason="r")
    w.run("user", "WithdrawConstraint", constraint=gone, reason="r")
    assert [w.state(c) for c in (assigned, cleared, gone)] == ["Assigned", "Cleared", "Withdrawn"]
    typed = w.rows(
        "SELECT event_type FROM events WHERE event_type LIKE 'Constraint.%' "
        "AND event_type <> 'Constraint.Raised' ORDER BY seq"
    )
    assert [r["event_type"] for r in typed] == [
        "Constraint.Assigned",
        "Constraint.Cleared",
        "Constraint.Withdrawn",
    ]


def test_a_check_constraint_is_waived_by_its_command(w: c2.C2) -> None:
    iwp = c2.iwp_in_check(w)
    cid = make(w, iwp, "check")
    w.run("waiver", "ClearConstraint", constraint=cid, reason="r")
    assert (w.state(cid), w.row(cid)["suppress_hash"]) == ("Cleared", c2.H1)


def test_links_on_a_constraint_still_work(w: c2.C2) -> None:
    iwp = c2.iwp_in_check(w)
    cid = make(w, iwp, "manual")
    other = str(w.call("user", "CreateIwp", discipline="PIP", title="O").stream_id)
    with open_uow(w.db) as uow:
        added = handle_add_link(
            uow,
            AddLink(
                actor="user:user",
                source="test",
                scope=SCOPE,
                from_id=cid,
                to_id=other,
                relation="references",
            ),
        )
    with open_uow(w.db) as uow:
        handle_retract_link(
            uow,
            RetractLink(
                actor="user:user",
                source="test",
                scope=SCOPE,
                link_id=added.stream_id,
                reason="r",
            ),
        )


def test_every_life_of_link_and_file_command_is_allowed() -> None:
    for command in (
        "AddLink",
        "SuggestLink",
        "AttachFile",
        "AcceptLink",
        "DeclineLink",
        "RepinLink",
        "VerifyLink",
        "FlagLink",
        "RetractLink",
    ):
        require_generic_command("core.Constraint", command)


def test_no_transition_is_offered_and_the_state_shows(w: c2.C2) -> None:
    iwp = c2.iwp_in_check(w)
    cid = make(w, iwp, "check")
    with open_uow(w.db, readonly=True) as uow:
        status = workflow_status(uow, cid)
        offered = workflow_status(uow, iwp)
    assert (status.state, status.options) == ("Open", [])
    assert offered.options  # a record of another type keeps its options

    context = DispatchContext(
        record=RecordRef(id=cid, record_type="core.Constraint"),
        scope=SCOPE,
        actor="user:user",
        today="2026-12-01",
        now="2026-12-01T00:00:00Z",
    )
    for target in ("Withdrawn", "no such state"):
        parsed = ParsedDispatch(line=f"/status {target}", args=StatusArgs(target=target))
        with open_uow(w.db, readonly=True) as uow:
            planned = StatusTarget().plan(uow, context, parsed)
        assert isinstance(planned, Problem)
        assert planned.message == text_of("TransitionWorkflow")


def test_an_agent_is_refused_at_filing(w: c2.C2) -> None:
    iwp = c2.iwp_in_check(w)
    cid = make(w, iwp, "manual")
    before = events(w)
    command = TransitionWorkflow(**common(w, "user", cid), transition="withdraw")
    command = command.model_copy(update={"actor": "agent:bot", "source": "mcp"})

    def factory(readonly: bool = False) -> Any:
        return open_uow(w.db, readonly=readonly)

    with pytest.raises(ServiceError) as refused:
        proposals.precheck(factory, tool="transition_workflow", command=command)
    assert str(refused.value) == text_of("TransitionWorkflow")
    assert events(w) == before


def test_a_ledger_with_a_generic_transition_still_rebuilds(w: c2.C2) -> None:
    """What a ledger holds from before this rule: ``Workflow.Transitioned`` and no typed event."""
    iwp = c2.iwp_in_check(w)
    cid = make(w, iwp, "check")
    w.move(cid, "withdraw")  # the same event a generic command appended
    rebuild_projections(w.db)
    assert w.state(cid) == "Withdrawn"
    assert w.scalar("SELECT COUNT(*) FROM events WHERE event_type = 'Constraint.Withdrawn'") == 0
