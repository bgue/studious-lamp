"""Crews (P2-RT2A S2, ADR-0070 decision 1): each rule with its exact text, who may act, the spans.

The clock is the engine's: ``at`` moves it, so a crew can have past days. The project sets no zone,
so its site days are those of the default zone; at noon UTC that is the same day.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_cli.main import app
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import require_command_access
from tl_core.intent import check_intent, intent_scope
from tl_core.kit import engine
from tl_core.kit.errors import KitRuleError, KitStateError
from tl_core.modules import require_generic
from tl_core.services.commands import UpdateRecord, VoidRecord
from tl_core.services.errors import UnsupportedRecordTypeError
from tl_core.services.links import AddLink, handle_add_link
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import handle_update_record, handle_void_record
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_mod_assign import crew_errors as ce
from tl_testkit.kit.world import OTHER_SCOPE, SCOPE, KitWorld
from typer.testing import CliRunner

EARLY, TODAY = "2026-03-01", "2026-03-10"
YESTERDAY, TOMORROW, LATER = "2026-03-09", "2026-03-11", "2026-03-20"
PEOPLE = ("lead", "worker", "reader")
ACTS = ("AddCrewMember", "EndCrewMember", "SetForeman", "DisbandCrew")

Clock = Callable[[str], None]


@pytest.fixture
def at(monkeypatch: pytest.MonkeyPatch) -> Clock:
    def move(day: str) -> None:  # a day (noon UTC), or a UTC time
        now = datetime.fromisoformat(day if "T" in day else f"{day}T12:00:00").replace(tzinfo=UTC)
        monkeypatch.setattr(engine, "utcnow", lambda: now)

    move(TODAY)
    return move


@pytest.fixture
def world(new_db: Callable[[], DbTarget], at: Clock) -> KitWorld:
    db = new_db()
    create_schema(db)
    made = KitWorld(db, "assign")
    made.people()
    return made


def _users(*names: str) -> str:
    return ",".join(f"user:{name}" for name in names)


def _form(world: KitWorld, name: str = "Concrete A", **more: Any) -> str:
    fields: dict[str, Any] = {"members": _users("lead", "worker"), "foreman": "user:lead"}
    fields |= more
    return str(world.call("FormCrew", name=name, **fields).stream_id)


def _call(world: KitWorld, command: str, crew: str, member: str = "", **more: Any) -> Any:
    if member:
        more["member"] = f"user:{member}"
    return world.call(command, crew=crew, **more)


def _refused(world: KitWorld, message: str, run: Callable[[], Any]) -> None:
    before = world.event_count()
    with pytest.raises(KitRuleError) as caught:
        run()
    assert str(caught.value) == message
    assert world.event_count() == before


def _spans(world: KitWorld, crew: str, table: str = "member") -> list[tuple[str, str, str | None]]:
    rows = world.rows(
        f"SELECT account, from_day, to_day FROM cur_assign_crew_{table} WHERE crew_id = :c "
        "ORDER BY from_day, account",
        c=crew,
    )
    return [(r["account"].removeprefix("user:"), r["from_day"], r["to_day"]) for r in rows]


def _on(world: KitWorld, crew: str, day: str) -> tuple[set[str], set[str]]:
    """The members and the foreman of the crew on ``day``."""
    members, foreman = (
        {a for a, start, end in _spans(world, crew, table) if start <= day <= (end or "9999")}
        for table in ("member", "foreman")
    )
    return members, foreman


def _account(world: KitWorld, name: str, kind: Any = "person") -> str:
    with open_uow(world.db) as uow:
        return accounts.create_account(
            uow,
            username=name,
            display_name=name,
            kind=kind,
            roles=["user"],
            password=None,
            by="svc:test",
        ).account_id


# --- the life ---


def test_forming_writes_the_members_and_the_foreman_in_one_unit(world: KitWorld) -> None:
    made = world.call(
        "FormCrew",
        name="Concrete A",
        trade="concrete",
        members="user:lead\r\n user:worker, user:lead,\n",
        foreman="user:worker",
    )
    crew = str(made.stream_id)
    assert made.key == "P123-CRW-0001"
    assert [e.event_type for e in made.events] == [
        "Record.Created",
        "Crew.Formed",
        "Crew.MemberAdded",
        "Crew.MemberAdded",
        "Crew.ForemanSet",
    ]
    assert len({e.correlation_id for e in made.events}) == 1
    assert _spans(world, crew) == [("lead", TODAY, None), ("worker", TODAY, None)]
    assert _spans(world, crew, "foreman") == [("worker", TODAY, None)]
    assert world.scalar("SELECT trade FROM cur_assign_crew WHERE id = :i", i=crew) == "concrete"


def test_today_is_the_day_of_the_site_not_of_utc(world: KitWorld, at: Clock) -> None:
    at(f"{TODAY}T03:30:00")  # still the evening of the day before on the site
    crew = _form(world, from_day=YESTERDAY)
    assert _spans(world, crew, "foreman") == [("lead", YESTERDAY, None)]
    _refused(world, ce.MSG_PAST, lambda: _form(world, name="Concrete B", from_day="2026-03-08"))
    _call(world, "DisbandCrew", crew)
    assert _spans(world, crew, "foreman") == [("lead", YESTERDAY, YESTERDAY)]


def test_a_name_is_of_one_live_crew_of_a_project(world: KitWorld) -> None:
    crew = _form(world)
    _refused(world, ce.MSG_NAME_TAKEN, lambda: _form(world))
    _refused(world, ce.MSG_NAME_TAKEN, lambda: _form(world, name=" concrete  a"))
    world.call("FormCrew", scope=OTHER_SCOPE, name="Concrete A", members=_users("lead"),
               foreman="user:lead")  # fmt: skip
    _call(world, "DisbandCrew", crew)
    again = _form(world)  # a disbanded crew's name is free
    assert again != crew
    _refused(world, ce.MSG_NAME_TAKEN, lambda: _form(world))


@pytest.mark.parametrize(
    "who",
    [
        "agent:helper",
        "user:helper",  # an agent account written as a person
        "sim:pump",
        "user:pump",  # a sim account: only its kind tells
        "user:nobody",
        "company:acme",
        "lead",
        "user:Lead",
        "user:gone",
    ],
)
def test_only_an_active_person_account_is_a_member_or_foreman(world: KitWorld, who: str) -> None:
    _account(world, "helper", "agent")
    _account(world, "pump", "sim")
    with open_uow(world.db) as uow:
        gone = accounts.create_account(
            uow, username="gone", display_name="gone", kind="person", roles=["user"],
            password=None, by="svc:test",
        ).account_id  # fmt: skip
        accounts.disable(uow, account_id=gone, by="user:ada", reason="left")
    crew = _form(world)
    no = ce.MSG_NO_ACCOUNT
    _refused(world, no, lambda: _form(world, "B", members=f"user:lead,{who}"))
    _refused(world, no, lambda: _form(world, "B", foreman=who))
    _refused(world, no, lambda: world.call("AddCrewMember", crew=crew, member=who))
    _refused(world, no, lambda: world.call("SetForeman", crew=crew, member=who))


@pytest.mark.parametrize("day", [YESTERDAY, "2026-02-30", "2026-13-01"])
def test_no_change_is_dated_before_today_or_off_the_calendar(world: KitWorld, day: str) -> None:
    crew = _form(world)
    past = ce.MSG_PAST
    _refused(world, past, lambda: _form(world, "B", from_day=day))
    _refused(world, past, lambda: _call(world, "AddCrewMember", crew, "reader", from_day=day))
    _refused(world, past, lambda: _call(world, "EndCrewMember", crew, "worker", to_day=day))
    _refused(world, past, lambda: _call(world, "SetForeman", crew, "worker", from_day=day))


def test_a_day_that_is_not_shaped_as_one_is_refused_by_the_command(world: KitWorld) -> None:
    with pytest.raises(ValidationError):
        _form(world, from_day="tomorrow")


def test_the_foreman_is_a_member_on_the_day_and_stays_one(world: KitWorld) -> None:
    no = ce.MSG_FOREMAN_NOT_MEMBER
    _refused(world, no, lambda: _form(world, foreman="user:reader"))
    crew = _form(world)
    _refused(world, no, lambda: _call(world, "SetForeman", crew, "reader"))
    _call(world, "AddCrewMember", crew, "reader", from_day=LATER)
    _refused(world, no, lambda: _call(world, "SetForeman", crew, "reader"))  # not yet a member
    _call(world, "EndCrewMember", crew, "worker", to_day=LATER)
    _refused(world, no, lambda: _call(world, "SetForeman", crew, "worker"))  # the span is not open
    _call(world, "SetForeman", crew, "reader", from_day=LATER)


def test_nobody_is_added_twice(world: KitWorld) -> None:
    crew = _form(world)
    twice = ce.MSG_ALREADY_IN
    _refused(world, twice, lambda: _call(world, "AddCrewMember", crew, "worker"))
    _refused(world, twice, lambda: _call(world, "AddCrewMember", crew, "worker", from_day=LATER))
    _call(world, "EndCrewMember", crew, "worker")  # today is the last day
    _refused(world, twice, lambda: _call(world, "AddCrewMember", crew, "worker"))
    _call(world, "AddCrewMember", crew, "worker", from_day=TOMORROW)
    _call(world, "AddCrewMember", crew, "reader", from_day=LATER)
    _refused(world, twice, lambda: _call(world, "AddCrewMember", crew, "reader"))  # joins later
    assert _spans(world, crew)[1:] == [
        ("worker", TODAY, TODAY),
        ("worker", TOMORROW, None),
        ("reader", LATER, None),
    ]


def test_only_a_member_on_the_day_is_ended(world: KitWorld) -> None:
    crew = _form(world)
    out = ce.MSG_NOT_IN
    _refused(world, out, lambda: _call(world, "EndCrewMember", crew, "reader"))
    _call(world, "AddCrewMember", crew, "reader", from_day=LATER)
    _refused(world, out, lambda: _call(world, "EndCrewMember", crew, "reader", to_day=TOMORROW))
    _call(world, "EndCrewMember", crew, "reader", to_day=LATER)
    _call(world, "EndCrewMember", crew, "worker", to_day=TOMORROW)
    _refused(world, out, lambda: _call(world, "EndCrewMember", crew, "worker", to_day=LATER))
    assert _spans(world, crew)[1:] == [("worker", TODAY, TOMORROW), ("reader", LATER, LATER)]


def test_a_foreman_is_not_ended(world: KitWorld) -> None:
    crew = _form(world)
    first = ce.MSG_FOREMAN_FIRST
    _refused(world, first, lambda: _call(world, "EndCrewMember", crew, "lead"))
    _call(world, "SetForeman", crew, "worker", from_day=LATER)
    # lead is foreman up to the day before; worker from then on
    _refused(world, first, lambda: _call(world, "EndCrewMember", crew, "lead", to_day=TOMORROW))
    _refused(world, first, lambda: _call(world, "EndCrewMember", crew, "worker", to_day=LATER))
    _call(world, "EndCrewMember", crew, "lead", to_day="2026-03-19")


def test_a_new_foreman_ends_the_earlier_span_and_drops_the_later_ones(world: KitWorld) -> None:
    crew = _form(world, members=_users(*PEOPLE))
    _call(world, "SetForeman", crew, "worker", from_day=LATER)
    assert _spans(world, crew, "foreman") == [
        ("lead", TODAY, "2026-03-19"),
        ("worker", LATER, None),
    ]
    _call(world, "SetForeman", crew, "reader", from_day=TOMORROW)
    assert _spans(world, crew, "foreman") == [("lead", TODAY, TODAY), ("reader", TOMORROW, None)]
    _call(world, "SetForeman", crew, "worker")  # from today: the spans of today on are gone
    assert _spans(world, crew, "foreman") == [("worker", TODAY, None)]


def test_a_crew_has_one_to_fifty_members(world: KitWorld) -> None:
    names = [f"m{n:02d}" for n in range(51)]
    for name in names:
        _account(world, name)
    size = ce.MSG_SIZE
    _refused(world, size, lambda: _form(world, members=" ,\n,", foreman="user:m00"))
    _refused(world, size, lambda: _form(world, members=_users(*names), foreman="user:m00"))
    crew = _form(world, members=_users(*names[:50]), foreman="user:m00")
    _refused(world, size, lambda: _call(world, "AddCrewMember", crew, "m50"))
    _call(world, "EndCrewMember", crew, "m01")
    _refused(world, size, lambda: _call(world, "AddCrewMember", crew, "m50"))  # m01 is in today
    _call(world, "AddCrewMember", crew, "m50", from_day=TOMORROW)


def test_disbanding_ends_every_span_and_takes_nothing_more(world: KitWorld, at: Clock) -> None:
    at(EARLY)
    crew = _form(world)
    at(TODAY)
    _call(world, "AddCrewMember", crew, "reader", from_day=LATER)
    _call(world, "SetForeman", crew, "worker", from_day=LATER)
    done = _call(world, "DisbandCrew", crew)
    assert done.events[0].payload["to_day"] == TODAY
    assert _spans(world, crew) == [("lead", EARLY, TODAY), ("worker", EARLY, TODAY)]
    assert _spans(world, crew, "foreman") == [("lead", EARLY, TODAY)]
    for command in ACTS:
        before = world.event_count()
        with pytest.raises(KitStateError) as caught:
            _call(world, command, crew, "" if command == "DisbandCrew" else "reader")
        assert str(caught.value) == "a disbanded crew accepts no further change"
        assert world.event_count() == before


def test_no_past_day_ever_changes(world: KitWorld, at: Clock) -> None:
    at(EARLY)
    crew = _form(world)
    _account(world, "extra")
    at(TODAY)
    past = [f"2026-03-{d:02d}" for d in range(1, 10)]
    before = [_on(world, crew, day) for day in past]
    assert before[0] == ({"lead", "worker"}, {"lead"})
    acts: list[tuple[str, str, dict[str, Any]]] = [
        ("AddCrewMember", "reader", {}),
        ("SetForeman", "reader", {"from_day": LATER}),
        ("SetForeman", "worker", {}),
        ("EndCrewMember", "lead", {}),
        ("AddCrewMember", "extra", {"from_day": LATER}),
        ("SetForeman", "reader", {}),
        ("EndCrewMember", "worker", {"to_day": TOMORROW}),
        ("DisbandCrew", "", {}),
    ]
    for command, member, more in acts:
        _call(world, command, crew, member, **more)
        assert [_on(world, crew, day) for day in past] == before, command


def test_a_rebuild_gives_the_live_rows(world: KitWorld, at: Clock) -> None:
    at(EARLY)
    crew = _form(world, members=_users(*PEOPLE))
    at(TODAY)
    _call(world, "SetForeman", crew, "worker", from_day=LATER)
    _call(world, "SetForeman", crew, "reader", from_day=TOMORROW)
    _call(world, "EndCrewMember", crew, "worker")
    _call(world, "AddCrewMember", crew, "worker", from_day=LATER)
    other = _form(world, "B")
    _call(world, "DisbandCrew", other)

    def rows() -> list[Any]:
        head = world.rows("SELECT id, scope, trade, last_seq FROM cur_assign_crew ORDER BY id")
        spans = [_spans(world, c, t) for c in (crew, other) for t in ("member", "foreman")]
        return [head, spans]

    live = rows()
    rebuild_projections(world.db)
    assert rows() == live


# --- who may act ---


def _as(world: KitWorld, actor: str, command: str, **fields: Any) -> None:
    """``KitWorld.call`` for any actor text: the word, the intent, the handler as the viewer."""
    row = world.command_row(command)
    cmd = row.model(actor=actor, source="test", scope=SCOPE, **fields)
    with open_uow(world.db) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        viewer = cf.viewer_for_actor(conn, actor)
        cmd = check_intent(cmd, conn, viewer)
        with cf.use_viewer(viewer), intent_scope(cmd.intent):
            row.handler(uow, cmd)


@pytest.mark.parametrize("actor", ["user:worker", "agent:helper"])
def test_a_plain_user_and_an_agent_are_refused_every_command(world: KitWorld, actor: str) -> None:
    _account(world, "helper", "agent")
    crew = _form(world)
    calls: dict[str, dict[str, Any]] = {
        "FormCrew": {"name": "B", "members": "user:lead", "foreman": "user:lead"},
        "AddCrewMember": {"crew": crew, "member": "user:reader"},
        "EndCrewMember": {"crew": crew, "member": "user:worker"},
        "SetForeman": {"crew": crew, "member": "user:worker"},
        "DisbandCrew": {"crew": crew},
    }
    before = world.event_count()
    for command, fields in calls.items():
        with pytest.raises(ForbiddenError):
            _as(world, actor, command, **fields)
    assert world.event_count() == before


def test_no_generic_command_runs_on_a_crew(world: KitWorld) -> None:
    crew = _form(world)
    other = _form(world, "B")
    version = world.version(crew)
    who: dict[str, Any] = {"actor": "user:ada", "source": "test", "scope": SCOPE}
    on = {**who, "stream_id": crew, "expected_version": version}
    attempts: list[tuple[Callable[..., Any], Any]] = [
        (handle_update_record, UpdateRecord(**on, changes={"title": "x"})),
        (handle_void_record, VoidRecord(**on, reason="x")),
        (handle_add_link, AddLink(**who, from_id=crew, to_id=other)),
        (handle_set_pset_values, SetPsetValues(**on, pset="p", layer="custom", values={"x.a": 1})),
        (
            handle_transition_workflow,
            TransitionWorkflow(**on, transition="disband", reason=None),
        ),
    ]
    events = world.event_count()
    for handler, command in attempts:
        with pytest.raises(UnsupportedRecordTypeError), open_uow(world.db) as uow:
            handler(uow, command)
    # a file is announced or attached through this one gate (``tl_core.files.service``)
    with pytest.raises(UnsupportedRecordTypeError), open_uow(world.db) as uow:
        require_generic(uow.conn(), "assign.Crew", "AttachFile", crew, actor="user:ada")
    assert world.event_count() == events


# --- the command line ---


def test_the_group_has_the_kit_verbs_and_the_assignment_reads(tmp_path: Any) -> None:
    db = tmp_path / "tl.db"
    create_schema(db)
    out = CliRunner().invoke(app, ["--db", str(db), "assign", "--help"]).output
    for verb in (
        "list",
        "show",
        "form",
        "add-member",
        "end-member",
        "set-foreman",
        "disband",
        "ls",
        "show-assignment",
        "today",
    ):
        assert f" {verb} " in out, verb
