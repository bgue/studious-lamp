"""A crew as the assignee (P2-RT2A S3, ADR-0070 decision 2 and its amendment of d2).

The clock is moved by ``at``. The crew is ``rob`` (the foreman) and ``ria``; ``con`` confirms from
outside it and ``con2``, a controller, is the member who records nothing.
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import sitetime
from tl_core.auth.errors import ForbiddenError
from tl_core.kit import engine
from tl_core.kit.errors import KitRuleError, KitStateError
from tl_core.settings.service import set_setting
from tl_mod_assign import crew_set, views
from tl_mod_assign import errors as ae
from tl_mod_assign.cli import assignment_line, assignment_lines
from tl_mod_assign.handlers import life
from tl_mod_assign.testing import SPEC, RtWorld
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_route import errors as e
from tl_mod_route.handlers import step
from tl_testkit.quality.punch_world import SCOPE

TODAY, LATE = "2026-03-10", "2026-03-16"
START, END = "2026-03-12", "2026-03-14"
ASSIGNEE = "the person a step was assigned to may not confirm it"
DOER = "the person who did a step may not confirm it"
FOREMAN = "only the crew's foreman may accept it"
MADE_UP = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"

Clock = Callable[[str], None]


@pytest.fixture
def at(monkeypatch: pytest.MonkeyPatch) -> Clock:
    def move(day: str) -> None:  # noon UTC of the day, which is the same day on the site
        now = datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=UTC)
        for module in (engine, crew_set, life, step):  # ``step``: the day work was recorded
            monkeypatch.setattr(module, "utcnow", lambda: now)

    move(TODAY)
    return move


def _crew(world: RtWorld, *members: str, foreman: str = "rob", **more: Any) -> str:
    names = members or ("rob", "ria")
    fields = {"name": "Concrete A", "members": ",".join(f"user:{n}" for n in names), **more}
    made = world.run("con", "FormCrew", {**fields, "foreman": f"user:{foreman}"})
    return str(made.stream_id)


def _member(world: RtWorld, command: str, crew: str, who: str, **more: Any) -> None:
    world.call("con", command, crew=crew, member=f"user:{who}", **more)


def _offer(
    world: RtWorld,
    crew: str,
    traveler: str,
    *keys: str,
    start: str = START,
    end: str = END,
    who: str = "uma",
    kind: str = "crew",
) -> str:
    lines = [
        {"kind": "step", "traveler_id": traveler, "step_key": k} for k in keys or ("formwork",)
    ]
    made = world.call(
        who,
        "OfferAssignment",
        assignee_kind=kind,
        assignee_id=crew,
        window_start=start,
        window_end=end,
        lines=lines,
    )
    return str(made.stream_id)


def _on(world: RtWorld, who: str, command: str, assignment: str) -> Any:
    return world.call(who, command, assignment_id=assignment)


def _seen(world: RtWorld, traveler: str, *keys: str) -> list[dict[str, Any]]:
    return [
        {
            "traveler_id": traveler,
            "step_key": k,
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, k),
        }
        for k in keys or ("formwork",)
    ]


def _confirm(world: RtWorld, who: str, assignment: str, traveler: str) -> None:
    world.call(who, "ConfirmAssignment", assignment_id=assignment, seen=_seen(world, traveler))


def _says(world: RtWorld, error: type[Exception], message: str, run: Callable[[], Any]) -> None:
    before = world.count("events")
    with pytest.raises(error) as caught:
        run()
    assert str(caught.value) == message
    assert world.count("events") == before


def _barred(world: RtWorld, who: str, assignment: str, traveler: str) -> None:
    """``who`` is refused at every door a step or its assignment is signed off by."""
    step: dict[str, Any] = {"traveler_id": traveler, "step_key": "formwork", "attempt": 1}
    ids = world.fact_ids(traveler, "formwork")
    _says(
        world,
        ForbiddenError,
        ASSIGNEE,
        lambda: world.call(who, "ConfirmStep", seen_fact_event_ids=ids, **step),
    )
    for act, message in (("RefuseStep", ASSIGNEE), ("WaiveStep", DOER)):
        _says(world, ForbiddenError, message, lambda a=act: world.call(who, a, reason="x", **step))


def _done_by(world: RtWorld, who: str, assignment: str, traveler: str) -> None:
    world.step(who, traveler, "formwork", assignment_id=assignment)
    _on(world, who, "MarkAssignmentDone", assignment)


def _worked(
    world: RtWorld, at: Clock, crew: str, *, start: str = START, end: str = END
) -> tuple[str, str]:
    """A crew assignment accepted by ``rob`` and done by ``ria``: its id and the traveler's."""
    traveler = world.traveler()
    assignment = _offer(world, crew, traveler, start=start, end=end)
    _on(world, "rob", "AcceptAssignment", assignment)
    _done_by(world, "ria", assignment, traveler)
    return assignment, traveler


def _may_confirm(world: RtWorld, who: str, assignment: str, traveler: str) -> None:
    _confirm(world, who, assignment, traveler)
    assert world.state_of(assignment, "Offered") == "Confirmed"


def _may_not_confirm(world: RtWorld, who: str, assignment: str, traveler: str) -> None:
    _says(world, ForbiddenError, ae.MSG_DOER, lambda: _confirm(world, who, assignment, traveler))


# --- the life -------------------------------------------------------------------------------------


def test_a_crew_is_offered_accepted_by_its_foreman_and_done_by_a_member(
    world: RtWorld, at: Clock
) -> None:
    crew = _crew(world)
    traveler = world.traveler()
    assignment = _offer(world, crew, traveler)
    said = world.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Assignment.Offered'",
        i=assignment,
    )[0]["payload"]
    payload = json.loads(said) if isinstance(said, str) else said
    assert (payload["assignee_kind"], payload["assignee_id"]) == ("crew", crew)
    key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=crew)
    title = world.scalar("SELECT title FROM cur_core_record WHERE id = :i", i=assignment)
    assert title == f"Work for {key} Concrete A" and crew not in str(title)

    accept = "AcceptAssignment"
    _says(world, ForbiddenError, FOREMAN, lambda: _on(world, "ria", accept, assignment))
    _says(world, ForbiddenError, ae.MSG_NOT_ASSIGNEE, lambda: _on(world, "ian", accept, assignment))

    def record(who: str) -> Any:
        return world.step(who, traveler, "formwork", assignment_id=assignment)

    _says(world, e.RouteRuleError, e.MSG_ASSIGNMENT_MISMATCH, lambda: record("ria"))  # Offered
    _on(world, "rob", accept, assignment)
    _says(world, e.RouteRuleError, e.MSG_ASSIGNMENT_MISMATCH, lambda: record("ian"))
    done = "MarkAssignmentDone"
    _says(world, ForbiddenError, ae.MSG_NOT_ASSIGNEE, lambda: _on(world, "ian", done, assignment))
    _says(
        world,
        ae.AssignStateError,
        ae.MSG_LINES_NOT_RECORDED,
        lambda: _on(world, "ria", done, assignment),
    )
    world.step("ian", traveler, "formwork")  # an outsider's fact, not citing it, proves nothing
    _says(
        world,
        ae.AssignStateError,
        ae.MSG_LINES_NOT_RECORDED,
        lambda: _on(world, "ria", done, assignment),
    )
    record("ria")
    _on(world, "rob", done, assignment)  # another member's fact proves it
    _may_confirm(world, "con", assignment, traveler)


@pytest.mark.parametrize("kind", ["person", "crew"])
def test_only_a_fact_of_the_current_attempt_proves_the_work_done(
    world: RtWorld, at: Clock, kind: str
) -> None:
    traveler = world.traveler()
    to = _crew(world) if kind == "crew" else "user:rob"
    assignment = _offer(world, to, traveler, kind=kind)
    _on(world, "rob", "AcceptAssignment", assignment)
    world.step("rob", traveler, "formwork", assignment_id=assignment)
    world.call("con", "RefuseStep", traveler_id=traveler, step_key="formwork", attempt=1,
               reason="not as drawn")  # fmt: skip
    _says(
        world,
        ae.AssignStateError,
        ae.MSG_LINES_NOT_RECORDED,
        lambda: _on(world, "rob", "MarkAssignmentDone", assignment),
    )
    _done_by(world, "rob", assignment, traveler)


# --- who is barred --------------------------------------------------------------------------------


def test_a_member_who_recorded_nothing_is_barred_even_after_removal(
    world: RtWorld, at: Clock
) -> None:
    crew = _crew(world, "rob", "ria", "con2")
    assignment, traveler = _worked(world, at, crew)
    _barred(world, "con2", assignment, traveler)
    _may_not_confirm(world, "con2", assignment, traveler)
    _member(world, "EndCrewMember", crew, "con2")
    _barred(world, "con2", assignment, traveler)
    _may_not_confirm(world, "con2", assignment, traveler)
    _may_confirm(world, "con", assignment, traveler)


def test_who_joins_after_the_window_while_the_work_is_open_works_and_may_not_confirm(
    world: RtWorld, at: Clock
) -> None:
    crew = _crew(world)
    traveler = world.traveler()
    assignment = _offer(world, crew, traveler)
    _on(world, "rob", "AcceptAssignment", assignment)
    at(LATE)
    _member(world, "AddCrewMember", crew, "ian")
    _member(world, "AddCrewMember", crew, "con2")
    _done_by(world, "ian", assignment, traveler)
    _may_not_confirm(world, "con2", assignment, traveler)
    _barred(world, "con2", assignment, traveler)
    # joined the day after it was reported done: outside
    _member(world, "AddCrewMember", crew, "con", from_day="2026-03-17")
    _may_confirm(world, "con", assignment, traveler)


@pytest.mark.parametrize(
    ("start", "left", "barred"),
    [
        (START, "2026-03-05", False),  # before the window and before the day of the accept
        (START, "2026-03-09", False),
        (START, TODAY, True),  # the day it was accepted, ahead of the window
        ("2026-03-05", "2026-03-04", False),
        ("2026-03-05", "2026-03-05", True),  # to_day is the window's first day
    ],
)
def test_the_first_day_of_the_set(
    world: RtWorld, at: Clock, start: str, left: str, barred: bool
) -> None:
    at("2026-03-01")
    crew = _crew(world, "rob", "ria", "con2")
    _member(world, "EndCrewMember", crew, "con2", to_day=left)
    at(TODAY)
    assignment, traveler = _worked(world, at, crew, start=start)
    check = _may_not_confirm if barred else _may_confirm
    check(world, "con2", assignment, traveler)


@pytest.mark.parametrize(("joins", "barred"), [("2026-03-13", True), (END, True), (LATE, False)])
def test_the_last_day_of_the_set(world: RtWorld, at: Clock, joins: str, barred: bool) -> None:
    crew = _crew(world)
    assignment, traveler = _worked(world, at, crew)
    _member(world, "AddCrewMember", crew, "con2", from_day=joins)
    check = _may_not_confirm if barred else _may_confirm
    check(world, "con2", assignment, traveler)


def test_a_later_change_of_the_time_zone_lets_no_member_out(world: RtWorld, at: Clock) -> None:
    """The day it was accepted stays the day it was on the site then (S3 review F1)."""
    crew = _crew(world, "rob", "ria", "con2")
    _member(world, "EndCrewMember", crew, "con2")  # the last day is the day of the accept
    assignment, traveler = _worked(world, at, crew)
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=sitetime.KEY_TIME_ZONE, layer=SCOPE, value="Pacific/Auckland",
            reason="wrong zone", actor="user:ada", source="test",
        )  # fmt: skip
        assert crew_set.today(uow.conn(), SCOPE) == "2026-03-11"
    _barred(world, "con2", assignment, traveler)
    _may_not_confirm(world, "con2", assignment, traveler)


def test_whoever_accepted_it_or_reported_it_is_in_the_set(world: RtWorld, at: Clock) -> None:
    crew = _crew(world)
    assignment, traveler = _worked(world, at, crew)
    with open_uow(world.db, readonly=True) as uow:
        assert crew_set.refused_set(uow.conn(), assignment) == {"user:rob", "user:ria"}


@pytest.mark.parametrize("accepted", [True, False])
def test_a_member_of_a_cancelled_crew_assignment_is_barred(
    world: RtWorld, at: Clock, accepted: bool
) -> None:
    """Not accepted: the open owner question, answered strictly (``WITHDRAWN_OFFER_BARS``)."""
    crew = _crew(world, "rob", "con2")
    traveler = world.traveler()
    assignment = _offer(world, crew, traveler)
    if accepted:
        _on(world, "rob", "AcceptAssignment", assignment)
    world.call("uma", "CancelAssignment", assignment_id=assignment, reason="changed plan")
    world.step("ria", traveler, "formwork")
    _barred(world, "con2", assignment, traveler)


def _worked_beside_the_offer(world: RtWorld, at: Clock) -> tuple[str, str, str]:
    """``rob`` does the step on 10 March while the offer is open, so the record can name no
    assignment; ``con2`` was in the crew that day and no later. The clock is at 11 March."""
    crew = _crew(world, "rob", "ria", "con2")
    traveler = world.traveler()
    assignment = _offer(world, crew, traveler)
    world.step("rob", traveler, "formwork")
    _member(world, "EndCrewMember", crew, "con2")
    at("2026-03-11")
    return crew, traveler, assignment


@pytest.mark.parametrize("accepted", [True, False])
def test_who_was_in_the_crew_when_a_member_worked_beside_the_open_offer_is_barred(
    world: RtWorld, at: Clock, accepted: bool
) -> None:
    crew, traveler, assignment = _worked_beside_the_offer(world, at)
    if accepted:
        _on(world, "rob", "AcceptAssignment", assignment)
    else:
        world.call("con", "DisbandCrew", crew=crew)
    world.call("uma", "CancelAssignment", assignment_id=assignment, reason="changed plan")
    _barred(world, "con2", assignment, traveler)


def test_an_uncited_fact_in_the_facts_of_the_assignment_bars_its_day(
    world: RtWorld, at: Clock
) -> None:
    _, traveler, assignment = _worked_beside_the_offer(world, at)
    _on(world, "rob", "AcceptAssignment", assignment)
    world.step("ria", traveler, "formwork", assignment_id=assignment)
    _on(world, "ria", "MarkAssignmentDone", assignment)
    _may_not_confirm(world, "con2", assignment, traveler)
    _may_confirm(world, "con", assignment, traveler)


@pytest.mark.parametrize("bars", [True, False])
def test_work_beside_a_withdrawn_offer_bars_whatever_the_switch_says(
    world: RtWorld, at: Clock, monkeypatch: pytest.MonkeyPatch, bars: bool
) -> None:
    monkeypatch.setattr(crew_set, "WITHDRAWN_OFFER_BARS", bars)
    _, traveler, assignment = _worked_beside_the_offer(world, at)
    world.call("uma", "CancelAssignment", assignment_id=assignment, reason="changed plan")
    with open_uow(world.db, readonly=True) as uow:
        barred = crew_set.refused_set(uow.conn(), assignment)
    assert barred == {"user:rob", "user:ria", "user:con2"}
    _barred(world, "con2", assignment, traveler)


def test_work_of_someone_outside_the_crew_or_on_another_step_adds_nobody(
    world: RtWorld, at: Clock
) -> None:
    crew = _crew(world, "rob", "ria", "con2")
    traveler = world.traveler()
    assignment = _offer(world, crew, traveler, "rebar")
    world.step("rob", traveler, "formwork")  # not a step of the assignment
    world.step("ian", traveler, "rebar")  # not one of the crew
    _member(world, "EndCrewMember", crew, "con2")
    at("2026-03-11")
    _on(world, "rob", "AcceptAssignment", assignment)
    with open_uow(world.db, readonly=True) as uow:
        assert crew_set.refused_set(uow.conn(), assignment) == {"user:rob", "user:ria"}


# --- the offer ------------------------------------------------------------------------------------


def _refused_offer(world: RtWorld, to: str, traveler: str, **more: Any) -> None:
    _says(
        world,
        ae.AssignRuleError,
        ae.MSG_UNKNOWN_ASSIGNEE,
        lambda: _offer(world, to, traveler, **more),
    )


def _crew_of_another_project(world: RtWorld) -> str:
    spec = SPEC["FormCrew"]
    names: dict[str, Any] = {"name": "X", "members": "user:rob", "foreman": "user:rob"}
    with open_uow(world.db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), "user:con")
        with cf.use_viewer(viewer):
            cmd = spec.model(actor="user:con", source="test", scope="project:P999", **names)
            return str(spec.handler(uow, cmd).stream_id)


def test_every_crew_that_cannot_take_work_is_an_unknown_account(world: RtWorld, at: Clock) -> None:
    traveler = world.traveler()
    crew = _crew(world)
    not_yet = _crew(world, name="B", from_day="2026-03-11")  # no foreman today
    gone = _crew(world, name="C")
    world.call("con", "DisbandCrew", crew=gone)  # its spans still cover today
    elsewhere = _crew_of_another_project(world)
    for to in (MADE_UP, "user:rob", traveler, not_yet, gone, elsewhere):
        _refused_offer(world, to, traveler)
    _refused_offer(world, crew, traveler, kind="person")
    _offer(world, crew, traveler)


def test_an_uncleared_member_of_today_or_of_the_window_answers_as_a_made_up_crew(
    new_db: Any, schema_dir: Any, at: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_adapters.db import create_schema

    db = new_db()
    create_schema(db)
    walk = WalkWorld(db)
    walk.people()
    walk.editions()
    walk.build()
    walk.classify(monkeypatch)
    # the walk's own assignment holds formwork and rebar of the restricted traveler
    walk.call("dora", "CancelAssignment", assignment_id=walk.secret_assignment, reason="free")
    traveler = walk.secret_traveler
    today = _crew(walk, "dora", "rob", foreman="dora", name="A")  # the foreman may read
    later = _crew(walk, "dora", foreman="dora", name="B")
    _member(walk, "AddCrewMember", later, "rob", from_day=END)
    gone = _crew(walk, "dora", "rob", foreman="dora", name="C", from_day=TODAY)
    _member(walk, "EndCrewMember", gone, "rob")  # in today, out from tomorrow
    for to in (MADE_UP, today, later, gone):
        _refused_offer(walk, to, traveler, who="dora")
    _offer(walk, _crew(walk, "dora", "ada", foreman="dora", name="D"), traveler, who="dora")


# --- disband and the reads ------------------------------------------------------------------------


def test_after_the_disband_day_no_one_acts_but_cancel(world: RtWorld, at: Clock) -> None:
    crew = _crew(world, "rob", "ria", "con2")
    traveler = world.traveler()
    assignment = _offer(world, crew, traveler, "formwork", "rebar")
    _on(world, "rob", "AcceptAssignment", assignment)
    offered = _offer(world, crew, traveler, "embeds")
    world.step("ria", traveler, "formwork", assignment_id=assignment)
    world.call("con", "DisbandCrew", crew=crew)
    at("2026-03-11")
    no = ae.MSG_NOT_ASSIGNEE
    _says(world, ForbiddenError, no, lambda: _on(world, "rob", "AcceptAssignment", offered))
    _says(world, ForbiddenError, no, lambda: _on(world, "ria", "MarkAssignmentDone", assignment))
    _says(
        world,
        e.RouteRuleError,
        e.MSG_ASSIGNMENT_MISMATCH,
        lambda: world.step("ria", traveler, "rebar", assignment_id=assignment),
    )
    world.call("uma", "CancelAssignment", assignment_id=assignment, reason="disbanded")
    _barred(world, "con2", assignment, traveler)


def test_the_reads_name_the_crew_and_give_it_to_its_members(world: RtWorld, at: Clock) -> None:
    crew = _crew(world)
    traveler = world.traveler()
    assignment = _offer(world, crew, traveler, start=TODAY)
    key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=crew)

    def read(who: str, call: Callable[..., Any], *args: Any) -> Any:
        with open_uow(world.db, readonly=True) as uow:
            conn = uow.conn()
            viewer = cf.viewer_for_actor(conn, f"user:{who}")
            return call(conn, SCOPE, *args, viewer=viewer)

    def today(who: str, day: str = TODAY) -> list[Any]:
        return [d.row for d in read(who, views.my_work_today, f"user:{who}", day)]

    (row,) = today("ria")
    assert (row.assignee_kind, row.assignee_name) == ("crew", f"{key} Concrete A")
    assert today("ian") == []

    def acts(who: str) -> dict[str, tuple[str, ...]]:
        with open_uow(world.db, readonly=True) as uow:
            return views.acts_of(uow.conn(), SCOPE, [today("ria")[0]], f"user:{who}")

    hears = {row.key: ("accept", "decline", "counter")}
    assert [acts(w) for w in ("rob", "ria", "ian")] == [hears, {}, {}]
    _on(world, "rob", "AcceptAssignment", assignment)
    works = {row.key: ("on_the_way", "on_site", "done")}
    assert [acts(w) for w in ("rob", "ria", "ian")] == [works, works, {}]

    # what ``tl assign ls`` and ``show-assignment`` print (a server database needs a sign-in)
    detail = read("uma", views.assignment_detail, row.key)
    for out in (assignment_line(detail.row), "\n".join(assignment_lines(detail))):
        assert f"{key} Concrete A" in out and crew not in out

    _member(world, "EndCrewMember", crew, "ria")
    assert len(today("ria")) == 1 and today("ria", "2026-03-11") == []


# --- the two folds agree --------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(4))
def test_the_events_and_the_projection_say_the_same_of_every_day(
    world: RtWorld, at: Clock, seed: int
) -> None:
    pick = random.Random(seed)
    base = date.fromisoformat(TODAY)

    def day(offset: int) -> str:
        return (base + timedelta(days=offset)).isoformat()

    names = ("rob", "ria", "ian")
    crew = _crew(world)
    now = done = 0
    for _ in range(60):
        now += pick.choice((0, 0, 1, 2))
        at(day(now))
        act = pick.choice(("AddCrewMember", "EndCrewMember", "SetForeman") * 8 + ("DisbandCrew",))
        when = day(now + pick.randrange(6))
        try:
            if act == "DisbandCrew":
                world.call("con", act, crew=crew)
            else:
                field = "to_day" if act == "EndCrewMember" else "from_day"
                _member(world, act, crew, pick.choice(names), **{field: when})
            done += 1
        except (KitRuleError, KitStateError):
            continue
        if act == "DisbandCrew":
            break
    assert done > 0
    with open_uow(world.db, readonly=True) as uow:
        folded = crew_set.spans_of(uow.conn(), crew)
    for offset in range(-1, now + 8):
        on = day(offset)
        for table, got in (("member", folded.members_on(on)), ("foreman", folded.foreman_on(on))):
            rows = world.rows(
                f"SELECT account FROM cur_assign_crew_{table} WHERE crew_id = :c "
                "AND from_day <= :d AND (to_day IS NULL OR to_day >= :d)",
                c=crew,
                d=on,
            )
            assert {r["account"] for r in rows} == set(got), (seed, table, on)
