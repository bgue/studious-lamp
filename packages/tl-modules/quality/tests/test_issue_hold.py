"""The hold of ``close`` by an open CAR or NCR raised against the issue (P2-QUAL Q3a, ruling O2)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import event, text
from test_issue_commands import raise_issue, row, schema_dir, traveler_of
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import UpdateRecord, VoidRecord
from tl_core.services.errors import UnsupportedRecordTypeError
from tl_core.services.links import (
    AddLink,
    FlagLink,
    RepinLink,
    RetractLink,
    handle_add_link,
    handle_flag_link,
    handle_repin_link,
    handle_retract_link,
)
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import handle_update_record, handle_void_record
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_core.util import new_ulid
from tl_mod_assign.errors import MSG_LONG_TRAVELER, AssignRuleError
from tl_mod_assign.testing import FIXTURES, RtWorld, now
from tl_mod_quality.testing import PACKAGE
from tl_mod_quality.traveler_subject import ISSUE_SUBJECT
from tl_mod_route import readiness, views
from tl_mod_route.errors import MSG_ISSUE_TRAVELER, MSG_LINKED, RouteStateError
from tl_mod_route.handlers import confirm as route_confirm
from tl_testkit.quality.insp_world import answers, coded_checklist
from tl_testkit.quality.punch_world import SCOPE

__all__ = ["schema_dir"]  # the fixture of the test routes


def make_world(target: DbTarget) -> RtWorld:
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    for name in ("dora", "dina"):  # the two who are cleared for a restricted root
        made.person(name, ("user", "document_controller"))
        made.grant(name, "quality", "superuser")
        made.grant(name, "route", "superuser")
    return made


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    return make_world(new_db())


#: who plans, records and signs: the pair a restricted root takes is ``("dora", "dina")``
OPEN_PAIR = ("rob", "con")


def confirm(world: RtWorld, issue: str, key: str, by: tuple[str, str] = OPEN_PAIR) -> None:
    doer, who = by
    traveler = traveler_of(world, issue)
    world.step(doer, traveler, key, done_at=now())
    world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, key),
    )


def pass_gate(world: RtWorld, issue: str, by: tuple[str, str] = OPEN_PAIR) -> None:
    doer, who = by
    (inspection,) = world.traveler_gates(traveler_of(world, issue)).values()
    checklist = coded_checklist(world, "issue-verify", title="Verify", maker=doer, publisher=who)
    world.call(
        doer,
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call(doer, "RecordInspectionResult", inspection=inspection, answers=answers())
    world.call(who, "VerifyInspection", inspection=inspection)


def walk(world: RtWorld, issue: str) -> None:
    """Close a minor issue by its steps."""
    confirm(world, issue, "fix")
    pass_gate(world, issue)
    confirm(world, issue, "close")


def close_state(world: RtWorld, issue: str, who: str = "uma") -> tuple[str, str | None]:
    view = world.views(traveler_of(world, issue), who)["close"]
    return view.state, view.why


def held(world: RtWorld, issue: str, who: str = "uma") -> bool:
    return close_state(world, issue, who)[1] == readiness.WHY_LINKED


def refused(run: Callable[[], Any]) -> None:
    with pytest.raises(RouteStateError) as caught:
        run()
    assert str(caught.value) == MSG_LINKED


def ready_ncr(world: RtWorld, by: tuple[str, str] = OPEN_PAIR, **more: Any) -> str:
    """An NCR whose ``close`` is the next step."""
    ncr = raise_issue(world, "ncr", **more)
    confirm(world, ncr, "fix", by)
    pass_gate(world, ncr, by)
    return ncr


def acts_on_close(world: RtWorld, ncr: str, seen: list[str]) -> list[Callable[[], Any]]:
    step = {"traveler_id": traveler_of(world, ncr), "step_key": "close"}
    return [
        lambda: world.step("ria", step["traveler_id"], "close", done_at=now()),
        lambda: world.call("con", "ConfirmStep", attempt=1, seen_fact_event_ids=seen, **step),
        lambda: world.call("con", "WaiveStep", attempt=1, reason="no", **step),
    ]


def release_car(world: RtWorld, car: str, how: str) -> None:
    if how == "closed":
        walk(world, car)
    else:
        world.call("con", "VoidIssue", issue=car, reason="raised twice")


@pytest.mark.parametrize("release", ["closed", "voided"])
def test_an_open_car_holds_the_close_of_its_ncr(world: RtWorld, release: str) -> None:
    ncr = ready_ncr(world)
    traveler = traveler_of(world, ncr)
    car = raise_issue(world, "car", about_id=ncr)
    assert held(world, ncr) and not held(world, car)
    events = world.count("events")
    refused(acts_on_close(world, ncr, [])[0])  # record
    assert world.count("events") == events
    release_car(world, car, release)
    assert not held(world, ncr)
    world.step("rob", traveler, "close", done_at=now())
    seen = world.fact_ids(traveler, "close")
    again = raise_issue(world, "car", about_id=ncr)
    events = world.count("events")
    # the route takes a further fact on a step already recorded; it cannot be signed off
    for act in acts_on_close(world, ncr, seen)[1:]:
        refused(act)
    assert world.count("events") == events
    release_car(world, again, release)
    world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key="close",
        attempt=1,
        seen_fact_event_ids=seen,
    )
    assert row(world, ncr)["issue_status"] == "Closed"


def test_every_open_car_and_ncr_holds_and_no_other_kind_does(world: RtWorld) -> None:
    ncr = ready_ncr(world)
    for kind in ("qsr", "deficiency", "calibration"):
        raise_issue(world, kind, about_id=ncr)
    assert not held(world, ncr)
    first = raise_issue(world, "car", about_id=ncr)
    second = raise_issue(world, "car", about_id=ncr)
    world.call("con", "VoidIssue", issue=first, reason="no")
    assert held(world, ncr)
    world.call("con", "VoidIssue", issue=second, reason="no")
    assert not held(world, ncr)
    child = raise_issue(world, "ncr", about_id=ncr)
    assert held(world, ncr)
    walk(world, child)
    assert not held(world, ncr)


def test_an_assignment_takes_no_step_of_a_held_issue(world: RtWorld) -> None:
    ncr = ready_ncr(world)
    raise_issue(world, "car", about_id=ncr)
    events = world.count("events")
    line = {"kind": "step", "traveler_id": traveler_of(world, ncr), "step_key": "close"}
    with pytest.raises(AssignRuleError, match=MSG_LONG_TRAVELER):
        world.call(
            "uma",
            "OfferAssignment",
            assignee_id="user:rob",
            window_start="2026-12-01",
            window_end="2026-12-02",
            lines=[line],
        )
    assert world.count("events") == events


def test_the_blocker_is_one_statement_for_a_list_and_reads_no_blocked_row(world: RtWorld) -> None:
    ncrs = [raise_issue(world, "ncr") for _ in range(3)]
    for ncr in ncrs[:2]:
        raise_issue(world, "car", about_id=ncr)
    assert ISSUE_SUBJECT.blockers is not None
    with open_uow(world.db) as uow:
        conn = uow.conn()
        # the blocked issue's own row is missing: the answer still names its close
        conn.execute(text("DELETE FROM cur_quality_issue WHERE id = :i"), {"i": ncrs[0]})
        said: list[str] = []

        def note(_c: Any, _cur: Any, statement: str, *_: Any) -> None:
            said.append(statement)

        event.listen(conn, "before_cursor_execute", note)
        found = readiness.linked_steps(conn, "quality.Issue", ncrs)
        event.remove(conn, "before_cursor_execute", note)
        uow.conn().rollback()
    assert found == {ncrs[0]: {"close"}, ncrs[1]: {"close"}}
    assert len(said) == 1
    assert "cur_links" not in said[0]


def test_an_issue_raised_against_another_is_never_classed_above_it(world: RtWorld) -> None:
    item = world.scope_item()
    rooted = raise_issue(world, about_id=item)
    bare = raise_issue(world)
    inspection = str(
        world.call("uma", "PlanInspection", title="Check", subject_id=item, point="hold").stream_id
    )
    on_inspection = raise_issue(world, about_id=inspection)
    children: list[str] = []
    for parent in (rooted, bare, on_inspection):
        child = raise_issue(world, "car", about_id=parent)
        children += [child, raise_issue(world, "ncr", about_id=child)]  # against a child
    made = {r["id"]: r for r in world.rows("SELECT * FROM cur_quality_issue")}
    pairs = [(c, made[c["about_id"]]) for c in made.values() if c["about_id"] in made]
    assert len(pairs) == len(children)
    for child, parent in pairs:
        assert child["subject_id"] == (parent["subject_id"] or parent["id"])


def _generic(world: RtWorld, handler: Callable[..., Any], cmd: Any) -> None:
    with open_uow(world.db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
            handler(uow, cmd)


def test_the_generic_link_commands_neither_release_nor_make_a_hold(world: RtWorld) -> None:
    ncr = ready_ncr(world)
    car = raise_issue(world, "car", about_id=ncr)
    (link,) = world.rows("SELECT link_id FROM cur_links WHERE from_id = :i", i=car)
    who: dict[str, Any] = {"actor": "user:con", "source": "test", "scope": SCOPE}
    events = world.count("events")
    for handler, cmd in (
        (handle_retract_link, RetractLink(**who, link_id=link["link_id"], reason="no")),
        (handle_flag_link, FlagLink(**who, link_id=link["link_id"], status="broken", reason="no")),
        (handle_repin_link, RepinLink(**who, link_id=link["link_id"], pin="B")),
    ):
        with pytest.raises(Exception, match="rule of the module"):
            _generic(world, handler, cmd)
    assert world.count("events") == events and held(world, ncr)
    loose = raise_issue(world, "car")  # about nothing: a link a person adds holds nothing
    world.call("con", "VoidIssue", issue=car, reason="no")
    added = AddLink(**who, from_id=loose, to_id=ncr, relation="raised_against")
    _generic(world, handle_add_link, added)
    assert world.rows("SELECT link_id FROM cur_links WHERE from_id = :i", i=loose)
    assert not held(world, ncr)


@pytest.mark.parametrize("target", ["issue", "traveler"])
def test_the_generic_commands_change_neither_an_issue_nor_its_traveler(
    world: RtWorld, target: str
) -> None:
    ncr = raise_issue(world)
    record = ncr if target == "issue" else traveler_of(world, ncr)
    who: dict[str, Any] = {
        "actor": "user:con",
        "source": "test",
        "scope": SCOPE,
        "stream_id": record,
    }
    version = int(world.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=record))
    at: dict[str, Any] = {**who, "expected_version": version}
    events = world.count("events")
    for handler, cmd in (
        (handle_void_record, VoidRecord(**at, reason="no")),
        (handle_update_record, UpdateRecord(**at, changes={"title": "x"})),
        (
            handle_set_pset_values,
            SetPsetValues(**at, pset="prj.x", layer="project", values={"a": 1}),
        ),
        (handle_transition_workflow, TransitionWorkflow(**at, transition="void")),
    ):
        closed = f"{type(cmd).__name__} cannot change a .*record: it changes through"
        with pytest.raises(UnsupportedRecordTypeError, match=closed):
            _generic(world, handler, cmd)
    assert world.count("events") == events
    with pytest.raises(Exception) as caught:
        world.call("con", "VoidTraveler", traveler_id=traveler_of(world, ncr), reason="no")
    assert str(caught.value) == MSG_ISSUE_TRAVELER


@pytest.fixture
def gate_last(new_db: Callable[[], DbTarget], schema_dir: Path) -> Any:
    """A ``qsr`` route with its gate after ``close``, and a ``deficiency`` route with no
    ``close``."""
    path = schema_dir / f"{PACKAGE}.yaml"
    package = yaml.safe_load(path.read_text("utf-8"))
    for route in package["routes"]:
        steps = {s["key"]: s for s in route["steps"]}
        if route["id"] == "issue-qsr":
            close = {**steps["close"], "after": ["fix"]}
            verify = steps["verify"]  # a gate waits for every step above it
            route["steps"] = [steps["fix"], close, verify]
        if route["id"] == "issue-deficiency":
            route["steps"] = [steps["fix"]]
    path.write_text(yaml.safe_dump(package, sort_keys=False), "utf-8")
    with use_provider(DirectorySchemaProvider(schema_dir)):
        yield make_world(new_db())


def test_a_gate_after_close_is_not_verified_until_the_child_closes(gate_last: RtWorld) -> None:
    world = gate_last
    qsr = raise_issue(world, "qsr")
    confirm(world, qsr, "fix")
    confirm(world, qsr, "close")
    car = raise_issue(world, "car", about_id=qsr)
    refused(lambda: pass_gate(world, qsr))
    world.call("con", "VoidIssue", issue=car, reason="no")
    (inspection,) = world.traveler_gates(traveler_of(world, qsr)).values()
    world.call("con", "VerifyInspection", inspection=inspection)
    assert row(world, qsr)["issue_status"] == "Closed"


def test_a_kind_with_no_close_step_is_not_held(gate_last: RtWorld) -> None:
    world = gate_last
    found = raise_issue(world, "deficiency")
    raise_issue(world, "car", about_id=found)
    confirm(world, found, "fix")
    assert row(world, found)["issue_status"] == "Closed"


def test_qual_q9_one_person_alone_raises_waives_and_voids(world: RtWorld) -> None:
    """QUAL-Q9 is open: one holder of the words may do all three. A rule that changes this
    changes this test on purpose."""
    ncr = raise_issue(world, who="con")
    world.call(
        "con",
        "WaiveStep",
        traveler_id=traveler_of(world, ncr),
        step_key="fix",
        attempt=1,
        reason="n/a",
    )
    world.call("con", "VoidIssue", issue=ncr, reason="alone")
    assert row(world, ncr)["issue_status"] == "Void"


# --- a step signed or waived before the CAR was raised -------------------------------------------

_SHIPPED = FIXTURES / "packages" / "co.acme.quality-routes@1.0.0.yaml"


@pytest.fixture
def shipped(new_db: Callable[[], DbTarget], schema_dir: Path) -> Any:
    """The shipped NCR and CAR routes, their evidence taken off, and the signature and ``after``
    of ``close`` too: a signed ``close`` is confirmed only after every other step (SR1 F2), and an
    issue's steps only after those before them (SR2a), and these tests hold a traveler whose
    ``close`` came early."""
    routes = yaml.safe_load(_SHIPPED.read_text("utf-8"))["routes"]
    for route in routes:
        for step in route["steps"]:
            step.pop("evidence", None)
            if step["key"] == "close":
                step.pop("sign")
                step.pop("after", None)
    path = schema_dir / f"{PACKAGE}.yaml"
    package = yaml.safe_load(path.read_text("utf-8"))
    package["routes"] = routes
    path.write_text(yaml.safe_dump(package, sort_keys=False), "utf-8")
    with use_provider(DirectorySchemaProvider(schema_dir)):
        yield make_world(new_db())


def sign(world: RtWorld, issue: str, key: str, how: str) -> None:
    """Confirm the recorded step, or waive it."""
    step = {"traveler_id": traveler_of(world, issue), "step_key": key, "attempt": 1}
    if how == "waive":
        world.call("con", "WaiveStep", reason="n/a", **step)
    else:
        seen = world.fact_ids(step["traveler_id"], key)
        world.call("con", "ConfirmStep", seen_fact_event_ids=seen, **step)


@pytest.mark.parametrize("release", ["closed", "voided"])
@pytest.mark.parametrize("last", ["confirm", "waive"])
@pytest.mark.parametrize("early", ["confirm", "waive"])
def test_a_close_signed_before_the_car_holds_the_completing_act(
    shipped: RtWorld, early: str, last: str, release: str
) -> None:
    world = shipped
    ncr = raise_issue(world, "ncr")
    traveler = traveler_of(world, ncr)
    confirm(world, ncr, "disposition")
    for key in ("correct", "verify", *(["close"] if early == "confirm" else [])):
        world.step("rob", traveler, key, done_at=now())
    sign(world, ncr, "close", early)
    car = raise_issue(world, "car", about_id=ncr)
    sign(world, ncr, "correct", last)  # not the completing act
    events = world.count("events")
    refused(lambda: sign(world, ncr, "verify", last))
    assert world.count("events") == events
    assert row(world, ncr)["issue_status"] == "Open"
    if release == "closed":
        for key in ("root-cause", "actions", "actions-done", "effectiveness", "close"):
            confirm(world, car, key)
        assert row(world, car)["issue_status"] == "Closed"
    else:
        world.call("con", "VoidIssue", issue=car, reason="no")
    sign(world, ncr, "verify", last)
    assert row(world, ncr)["issue_status"] == "Closed"


def test_the_blocker_is_read_once_more_only_by_the_completing_act(
    shipped: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = shipped
    ncr = raise_issue(world, "ncr")
    real = readiness.linked_of
    reads: list[str] = []

    def counted(conn: Any, traveler: Any) -> Any:
        reads.append(traveler.id)
        return real(conn, traveler)

    monkeypatch.setattr(route_confirm, "linked_of", counted)
    seen: list[int] = []
    for key in ("disposition", "correct", "verify", "close"):
        reads.clear()
        confirm(world, ncr, key)
        seen.append(len(reads))
    assert seen == [1, 1, 1, 2]


def test_a_traveler_of_another_subject_type_asks_no_blocker(world: RtWorld) -> None:
    item = world.scope_item()
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        said: list[str] = []

        def note(_c: Any, _cur: Any, statement: str, *_: Any) -> None:
            said.append(statement)

        event.listen(conn, "before_cursor_execute", note)
        assert readiness.linked_steps(conn, "awp.ScopeItem", [item]) == {}
        event.remove(conn, "before_cursor_execute", note)
    assert said == []


# --- a restricted root ---------------------------------------------------------------------------


def _answer(run: Callable[[], Any]) -> tuple[type[Exception], str]:
    with pytest.raises(Exception) as caught:  # noqa: PT011 - the two answers are compared
        run()
    return type(caught.value), str(caught.value)


def _lowest(world: RtWorld, issue: str, traveler: str, seen: list[str]) -> list[Callable[[], Any]]:
    step = {"traveler_id": traveler, "step_key": "close"}
    return [
        lambda: world.call("con", "EditIssue", issue=issue, area="A9"),
        lambda: world.call("con", "VoidIssue", issue=issue, reason="no"),
        lambda: world.call(
            "con", "RaiseIssue", issue_type="car", title="x", severity="minor", about_id=issue
        ),
        lambda: world.step("con", traveler, "close", done_at=now()),
        lambda: world.call("con", "ConfirmStep", attempt=1, seen_fact_event_ids=seen, **step),
        lambda: world.call("con", "WaiveStep", attempt=1, reason="no", **step),
        lambda: world.views(traveler, "con"),
    ]


@pytest.mark.parametrize("blocked", [True, False])
def test_under_a_restricted_root_readers_agree_and_the_lowest_sees_a_missing_id(
    world: RtWorld, blocked: bool
) -> None:
    cleared = ("dora", "dina")
    ncr = ready_ncr(world, cleared, who="dora", about_id=world.hidden_record())
    traveler = traveler_of(world, ncr)
    if blocked:
        raise_issue(world, "car", who="dora", about_id=ncr)
    key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler))

    said: list[Any] = []
    for who in ("dora", "dina"):
        with open_uow(world.db, readonly=True) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
            detail = views.traveler_detail(uow.conn(), SCOPE, key, viewer=viewer)
        said.append((detail, world.views(traveler, who)))
    assert said[0] == said[1]
    assert held(world, ncr, "dora") is blocked

    events = world.count("events")
    real = [_answer(run) for run in _lowest(world, ncr, traveler, [])]
    gone = [_answer(run) for run in _lowest(world, new_ulid(), new_ulid(), [])]
    assert real == gone
    assert world.count("events") == events
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert views.traveler_detail(conn, SCOPE, key) is None
        assert views.next_ready_step(conn, SCOPE, key) is None
        assert views.traveler_list(conn, SCOPE).total == 0
