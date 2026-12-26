"""Every refusal of the module's handlers is the hand-written one: the same class, the same text.

The class and text of each were recorded from the hand-written module (``s8_oracle``).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit.engine import command_rows
from tl_core.kit.errors import MSG_STALE, MSG_UNKNOWN, KitRuleError, KitStateError
from tl_core.kit.hooks import CommandHooks, Ctx, KitHooks, Step
from tl_core.services.errors import RecordNotFoundError
from tl_mod_scaffold import _kit
from tl_mod_scaffold.hooks import HOOKS
from tl_schema.kit.ir import InputIR
from tl_testkit.scaffold.scaffold_world import SCOPE, SPEC, World
from tl_testkit.subjects import fill_subjects

from tests.kit import s8_oracle as s8
from tests.kit.s8_oracle import every_value_used  # noqa: F401
from tests.kit.test_s3_same import ERRORS, KitWorld, run

MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6PZ"
ACTS = tuple(c for c in _kit.KIT.commands if c.kind == "act")
EXTRA: dict[str, dict[str, Any]] = {
    "InspectScaffold": {"result": "fail"},
    "ModifyScaffold": {"reason": "x"},
    "DismantleScaffold": {"reason": "x"},
}
STATES = _kit.KIT.record("Scaffold").states


def who(command: str) -> str:
    return "sue" if command == "TagScaffoldGreen" else "uma"


def refusal(
    world: World, table: dict[str, Any], person: str, name: str, **fields: Any
) -> tuple[type[Exception], str]:
    with pytest.raises(Exception) as caught:
        run(world, table, person, name, **fields)
    return type(caught.value), str(caught.value)


def same(world: World, person: str, name: str, **fields: Any) -> tuple[str, str]:
    """The refusal of the module's table, which is the recorded one; nothing is written."""
    before = world.count()
    kind, message = refusal(world, SPEC, person, name, **fields)
    assert world.count() == before
    s8.expect("refusals", [kind.__name__, message])
    return kind.__name__, message


def in_state(world: World, state: str) -> str:
    sid = world.register()
    if state in ("Designed", "Erecting", "Inspected", "In Use"):
        return world.advance(sid, state)
    if state == "Modify":
        world.advance(sid, "In Use")
        world.call("uma", "ModifyScaffold", scaffold=sid, reason="x")
    elif state == "Dismantle":
        world.advance(sid, "Inspected")
        world.call("uma", "DismantleScaffold", scaffold=sid, reason="x")
    elif state == "Removed":
        world.call("uma", "RemoveScaffold", scaffold=sid)
    assert world.state(sid) == state
    return sid


def test_every_state_a_command_does_not_take(world: World) -> None:
    made = {state: in_state(world, state) for state in STATES}
    for command in ACTS:
        for state, sid in made.items():
            if state in command.states:
                continue
            kind, message = same(
                world, who(command.name), command.name, scaffold=sid, **EXTRA.get(command.name, {})
            )
            assert kind == "ScaffoldStateError"
            if state == "Removed":
                assert message == "a removed scaffold accepts no further change"
            else:
                assert message.startswith(f"a scaffold that is {state} does not take")


def test_a_stale_version_and_the_state_before_it(world: World) -> None:
    made = {state: in_state(world, state) for state in STATES}
    for command in ACTS:
        sid = made[command.states[0]]
        kind, message = same(
            world,
            who(command.name),
            command.name,
            scaffold=sid,
            expected_version=world.version(sid) + 1,
            **EXTRA.get(command.name, {}),
        )
        assert (kind, message) == ("StaleVersionError", MSG_STALE)
        kind, _ = same(
            world,
            who(command.name),
            command.name,
            scaffold=made["Removed"],
            expected_version=1,
            **EXTRA.get(command.name, {}),
        )
        assert kind == "ScaffoldStateError"  # the state is judged first


def hidden_request(world: World, request: str) -> None:
    """Point the request at a restricted record: hidden from all but a cleared person."""
    subject = world.hidden_record()
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_requisitions_scaffold_request SET for_record_id = :s WHERE id = :i"),
            {"s": subject, "i": request},
        )
        fill_subjects(uow.conn(), [request])


def test_hidden_missing_voided_other_type_other_project_and_company(world: World) -> None:
    request = world.request()
    hidden_request(world, request)
    hidden = world.register(request, who="dora")
    # Removed, so a state or stale answer here would say the record is there
    world.call("dora", "RemoveScaffold", scaffold=hidden)
    voided = world.register()
    with cf.system_view(), open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :v WHERE id = :i"),
            {"v": True, "i": voided},
        )
    there = world.register()
    other_type = world.iwp("IWP-2")
    for command in ACTS:
        extra = {**EXTRA.get(command.name, {}), "expected_version": 99}
        person = who(command.name)
        answers = {
            same(world, person, command.name, scaffold=target, **extra)
            for target in (MISSING, hidden, voided, other_type)
        }
        # ada holds every word on the other project too
        answers.add(same(world, "ada", command.name, scaffold=there, scope="project:P999", **extra))
        assert answers == {("RecordNotFoundError", MSG_UNKNOWN)}, command.name
        kind, message = same(world, "ada", command.name, scaffold=there, scope="company", **extra)
        assert kind == "ScaffoldScopeError"
        assert message == "scaffolds belong to a project; the scope is 'company'"


def test_a_hidden_input_is_refused_before_the_state_and_the_version(world: World) -> None:
    """Every record named is read before anything is said about the target."""

    class DesignFrom(_kit.DesignScaffold):
        request_id: str

    source = InputIR(
        name="request_id",
        label="Scaffold request",
        kind="record",
        record_types=("requisitions.ScaffoldRequest",),
    )
    design = _kit.KIT.command("DesignScaffold")
    command = replace(design, name="DesignFrom", inputs=(*design.inputs, source))
    rows = command_rows(replace(_kit.KIT, commands=(command,)), (DesignFrom,))
    table = {"DesignFrom": rows[0]}
    seen, hidden = world.request(), world.request()
    hidden_request(world, hidden)
    sid = in_state(world, "Removed")

    def said(request: str) -> tuple[type[Exception], str]:
        return refusal(
            world,
            table,
            "uma",
            "DesignFrom",
            scaffold=sid,
            request_id=request,
            expected_version=99,
        )

    assert said(hidden) == (RecordNotFoundError, MSG_UNKNOWN)
    # the same call with a readable input reaches the state: the order is what hid it above
    assert said(seen)[0] is KitStateError


def test_register_refuses_as_the_module_does(world: World) -> None:
    def register(request: str, **more: Any) -> tuple[str, str]:
        return same(world, "uma", "RegisterScaffold", request_id=request, title="A", **more)

    hidden = world.request()
    hidden_request(world, hidden)
    ok = world.request()
    for request in (MISSING, hidden, world.iwp("IWP-3")):
        assert register(request) == ("RecordNotFoundError", MSG_UNKNOWN)
    assert register(ok, scope="project:P999") == ("RecordNotFoundError", MSG_UNKNOWN)
    kind, _ = same(world, "ada", "RegisterScaffold", request_id=ok, title="A", scope="company")
    assert kind == "ScaffoldScopeError"
    assert register(world.request(approve=False)) == (
        "ScaffoldRuleError",
        "a scaffold needs an approved scaffold request",
    )
    world.register(ok)
    assert register(ok) == ("ScaffoldRuleError", "that scaffold request already has a scaffold")


def test_the_request_state_text_of_a_command_without_a_check(world: World) -> None:
    """The engine's own words; the request has not moved, so its state is the workflow's initial."""

    def never(ctx: Ctx[Any]) -> Step:
        raise AssertionError("prepare ran before the declared states were judged")

    register = replace(_kit.KIT.command("RegisterScaffold"), hooks=("prepare",))
    kit = replace(_kit.KIT, commands=(register,))
    hooks = KitHooks(commands={"RegisterScaffold": CommandHooks(prepare=never)})
    rows = command_rows(kit, (_kit.RegisterScaffold,), hooks)
    request = world.request(approve=False)
    with pytest.raises(KitRuleError) as caught:
        run(world, {register.name: rows[0]}, "uma", register.name, request_id=request, title="A")
    assert str(caught.value) == (
        "Scaffold request is Requested; it must be Approved or Scheduled or In progress or "
        "Done or Closed"
    )


@pytest.mark.parametrize(
    ("noun", "closed", "message"),
    [
        (
            "access tower",
            (),
            "an access tower that is Requested does not take DesignTower; "
            "it needs Designed or Erecting",
        ),
        ("tower", ("Requested",), "a requested tower accepts no further change"),
        ("hoist", ("Requested",), "a requested hoist accepts no further change"),
    ],
)
def test_the_state_texts_take_a_or_an(
    db: Any, noun: str, closed: tuple[str, ...], message: str
) -> None:
    world = KitWorld(db)
    world.people()
    sid = world.register()
    record = replace(_kit.KIT.record("Scaffold"), noun=noun, closed=closed)
    design = replace(
        _kit.KIT.command("DesignScaffold"), name="DesignTower", states=("Designed", "Erecting")
    )
    kit = replace(_kit.KIT, records=(record,), commands=(design,))
    model = type("DesignTower", (_kit.DesignScaffold,), {})
    rows = command_rows(kit, (model,))
    cmd = model(actor="user:uma", source="test", scope=SCOPE, scaffold=sid)
    with pytest.raises(KitStateError) as caught, open_uow(world.db) as uow:
        rows[0].handler(uow, cmd)
    assert str(caught.value) == message


@pytest.mark.parametrize(
    "step",
    [
        Step(),
        Step(values={"next_due_on": "2026-01-01", "extra": 1}),
        Step(values={"next_due_on": "2026-01-01"}, more_events=(("Scaffold.Invented", {}),)),
    ],
    ids=["missing value", "extra value", "undeclared event"],
)
def test_a_hook_that_returns_the_wrong_step_is_a_programming_error(
    world: World, step: Step
) -> None:
    assert HOOKS.commands["ErectScaffold"].prepare is not None
    hooks = replace(
        HOOKS,
        commands={**HOOKS.commands, "ErectScaffold": CommandHooks(prepare=lambda ctx: step)},
    )
    rows = command_rows(_kit.KIT, _kit.MODELS, hooks, ERRORS)
    table = {r.model.__name__: r for r in rows}
    sid = world.advance(world.register(), "Designed")
    before = world.count()
    with pytest.raises(LookupError):
        run(world, table, "uma", "ErectScaffold", scaffold=sid)
    assert world.count() == before
