"""The step guard group fails closed (P2-RT2A S1; ADR-0070 d4).

The entry points of the group are replaced, so the loader itself is what runs.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Any

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import make_uow_factory, open_uow
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import load_modules, use_modules
from tl_mod_assign.testing import RtWorld
from tl_mod_route import errors as e
from tl_mod_route import step_guards as sg
from tl_mod_route.step_guards import StepAsk, StepRefusal

UNCHECKED = "the assignment rules could not be checked; nothing was changed"
ITEM = StepAsk("project:P1", "traveler", "formwork", None)
NEVER_MADE = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"


@dataclass
class Point:
    name: str
    target: Any

    def load(self) -> Any:
        if isinstance(self.target, Exception):
            raise self.target
        return self.target


Install = Callable[..., list[str]]


@pytest.fixture
def install(monkeypatch: pytest.MonkeyPatch) -> Iterator[Install]:
    """Install these guards as the whole group; returns the list of discoveries made."""

    def _install(**guards: Any) -> list[str]:
        calls: list[str] = []

        def found(*, group: str) -> list[Point]:
            calls.append(group)
            return [Point(name, target) for name, target in guards.items()]

        monkeypatch.setattr(sg, "entry_points", found)
        sg.reset()
        return calls

    yield _install
    sg.reset()


def _silent(
    conn: Connection, actor: str, phase: str, items: Sequence[StepAsk]
) -> Mapping[Any, Any]:
    return {}


def _raising(
    conn: Connection, actor: str, phase: str, items: Sequence[StepAsk]
) -> Mapping[Any, Any]:
    raise KeyError("boom")


def _writing(
    conn: Connection, actor: str, phase: str, items: Sequence[StepAsk]
) -> Mapping[Any, Any]:
    conn.execute(text("UPDATE cur_core_record SET status = 'Gone'"))
    return {}


def _writable(conn: Connection) -> None:
    off = "SET LOCAL transaction_read_only = off" if _pg(conn) else "PRAGMA query_only=OFF"
    conn.exec_driver_sql(off)


def _pg(conn: Connection) -> bool:
    return conn.dialect.name == "postgresql"


def _unlocking(conn: Connection, *_: Any) -> Mapping[Any, Any]:
    _writable(conn)
    conn.execute(text("UPDATE cur_core_record SET status = 'Gone'"))
    return {}


def _committing(conn: Connection, *_: Any) -> Mapping[Any, Any]:
    conn.exec_driver_sql("COMMIT")
    return {}


def _returns(value: Any) -> Any:
    def guard(*_: Any) -> Any:
        return value

    return guard


BROKEN: dict[str, dict[str, Any]] = {
    "missing": {},
    "another name only": {"other": _silent},
    "load error": {"assign": ImportError("gone")},
    "another guard does not load": {"assign": _silent, "other": ImportError("gone")},
    "raising": {"assign": _raising},
    "writing": {"assign": _writing},
    "ending the transaction": {"assign": _committing},
    "returns nothing": {"assign": _returns(None)},
    "returns a list": {"assign": _returns([])},
    "refuses what was not asked": {"assign": _returns({ITEM: StepRefusal("state", "no")})},
}


@pytest.mark.parametrize("broken", list(BROKEN))
def test_a_broken_guard_refuses_every_act_with_the_fixed_text(
    world: RtWorld, install: Install, broken: str
) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")
    facts = world.fact_ids(traveler, "formwork")
    events = world.count("events")
    states = world.rows("SELECT id, status FROM cur_core_record ORDER BY id")
    install(**BROKEN[broken])
    step = {"traveler_id": traveler, "step_key": "formwork"}
    acts: list[tuple[str, str, dict[str, Any]]] = [
        ("rob", "RecordStep", {"traveler_id": traveler, "step_key": "rebar"}),
        ("con", "ConfirmStep", {**step, "attempt": 1, "seen_fact_event_ids": facts}),
        ("con", "RefuseStep", {**step, "attempt": 1, "reason": "no"}),
        ("con", "WaiveStep", {**step, "attempt": 1, "reason": "no"}),
    ]
    for who, command, fields in acts:
        with pytest.raises(e.RouteStateError) as caught:
            world.call(who, command, **fields)
        assert str(caught.value) == UNCHECKED, command
    assert world.count("events") == events
    assert world.rows("SELECT id, status FROM cur_core_record ORDER BY id") == states


@pytest.mark.parametrize(
    "answer",
    [{ITEM: "no"}, {ITEM: StepRefusal("other", "no")}],  # type: ignore[arg-type]
)
def test_an_answer_that_is_not_a_refusal_fails_closed(
    world: RtWorld, install: Install, answer: Any
) -> None:
    install(assign=_returns(answer))
    with open_uow(world.db) as uow, pytest.raises(e.RouteStateError) as caught:
        sg.ask(uow.conn(), "user:rob", sg.CONFIRM, [ITEM])
    assert str(caught.value) == UNCHECKED


@pytest.mark.parametrize(
    ("kind", "error"),
    [("rule", e.RouteRuleError), ("state", e.RouteStateError), ("forbidden", ForbiddenError)],
)
def test_the_first_refusal_is_raised_as_its_kind(
    world: RtWorld, install: Install, kind: Any, error: type[Exception]
) -> None:
    second = StepAsk("project:P1", "traveler", "rebar", None)
    install(
        assign=_returns({second: StepRefusal("state", "second"), ITEM: StepRefusal(kind, "first")}),
        other=_returns({ITEM: StepRefusal("state", "of a later guard")}),
    )
    with open_uow(world.db) as uow, pytest.raises(error) as caught:
        sg.ask(uow.conn(), "user:rob", sg.CONFIRM, [ITEM, second])
    assert type(caught.value) is error and str(caught.value) == "first"


def test_the_group_is_loaded_once(world: RtWorld, install: Install) -> None:
    calls = install(assign=_silent)
    with open_uow(world.db) as uow:
        sg.ask(uow.conn(), "user:rob", sg.WAIVE, [ITEM])
        sg.ask(uow.conn(), "user:rob", sg.WAIVE, [ITEM])
    assert calls == ["throughline.route.step_guards"]


def test_a_guard_that_unlocks_the_connection_changes_nothing(
    world: RtWorld, install: Install
) -> None:
    traveler = world.traveler()
    install(assign=_unlocking)
    with contextlib.suppress(e.RouteStateError):  # Postgres refuses the unlocking itself
        world.step("rob", traveler, "formwork")
    assert world.rows("SELECT id FROM cur_core_record WHERE status = 'Gone'") == []


def test_after_a_guard_that_commits_the_same_pool_still_writes(
    world: RtWorld, install: Install
) -> None:
    def commits(conn: Connection, *_: Any) -> Mapping[Any, Any]:
        conn.commit()
        return {}

    install(assign=commits)
    factory = make_uow_factory(world.db)
    try:
        for _ in range(2):
            with contextlib.suppress(Exception), factory() as uow:
                sg.ask(uow.conn(), "user:rob", sg.CONFIRM, [ITEM])
        with factory() as uow:
            uow.conn().execute(text("UPDATE cur_core_record SET title = title"))
    finally:
        factory.dispose()


def test_with_a_broken_guard_a_hidden_assignment_answers_as_a_missing_one(
    world: RtWorld, install: Install
) -> None:
    traveler, hidden = world.traveler(), world.hidden_record()
    install(assign=_raising)
    for cited in (hidden, NEVER_MADE):
        with pytest.raises(e.RouteStateError) as caught:
            world.step("rob", traveler, "formwork", assignment_id=cited)
        assert str(caught.value) == UNCHECKED


def test_a_silent_guard_does_not_open_a_hidden_assignment(world: RtWorld, install: Install) -> None:
    traveler, hidden = world.traveler(), world.hidden_record()
    install(assign=_silent)
    with pytest.raises(e.RouteRuleError) as caught:
        world.step("rob", traveler, "formwork", assignment_id=hidden)
    assert str(caught.value) == e.MSG_ASSIGNMENT_MISMATCH


def test_without_the_assign_module_no_assignment_can_be_cited(
    world: RtWorld, install: Install
) -> None:
    traveler = world.traveler()
    install()
    with use_modules([spec for spec in load_modules() if spec.name != "assign"]):
        with pytest.raises(e.RouteRuleError) as caught:
            world.step("rob", traveler, "formwork", assignment_id=NEVER_MADE)
    assert str(caught.value) == e.MSG_ASSIGNMENT_MISMATCH


def test_without_the_assign_module_its_guard_is_neither_needed_nor_run(
    world: RtWorld, install: Install
) -> None:
    traveler = world.traveler()
    others = [spec for spec in load_modules() if spec.name != "assign"]
    for guards, key in (({}, "formwork"), ({"assign": _raising}, "rebar")):
        install(**guards)
        with use_modules(others):
            world.step("rob", traveler, key)


def test_the_installed_group_has_the_assign_guard() -> None:
    assert [p.name for p in entry_points(group=sg.GROUP)] == ["assign"]
