"""What a hook's ``Step`` and ``after`` change in a run, on hand-written kits over scaffold."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from tl_core.kit.engine import command_rows
from tl_core.kit.hooks import CommandHooks, Ctx, KitHooks, Step
from tl_mod_scaffold import _kit
from tl_mod_scaffold.hooks import HOOKS
from tl_schema.kit.ir import CommandIR
from tl_testkit.scaffold.scaffold_world import World

from tests.kit.test_s3_same import run


def table(command: CommandIR, model: Any, hooks: CommandHooks) -> dict[str, Any]:
    kit = replace(_kit.KIT, commands=(command,))
    (row,) = command_rows(kit, (model,), KitHooks(commands={command.name: hooks}))
    return {command.name: row}


def test_a_step_without_a_transition_makes_no_move(world: World) -> None:
    command = replace(_kit.KIT.command("DesignScaffold"), hooks=("prepare",))
    assert dict(command.transitions) == {"Requested": "design"}
    hooks = CommandHooks(prepare=lambda ctx: Step(transition=None))
    sid = world.register()
    made = run(
        world,
        table(command, _kit.DesignScaffold, hooks),
        "uma",
        "DesignScaffold",
        scaffold=sid,
    )
    assert [e.event_type for e in made.events] == ["Scaffold.Designed"]
    assert world.state(sid) == "Requested" and made.version == world.version(sid)


def test_a_create_takes_the_title_and_the_key_of_the_step(world: World) -> None:
    command = replace(_kit.KIT.command("RegisterScaffold"), title="", hooks=("prepare",))
    real = HOOKS.commands["RegisterScaffold"].prepare
    assert real is not None

    def prepare(ctx: Ctx[Any]) -> Step:
        # "@" is refused in a typed key: a composed one may hold it
        return replace(real(ctx), title="Composed title", key="SCF@A")

    made = run(
        world,
        table(command, _kit.RegisterScaffold, CommandHooks(prepare=prepare)),
        "uma",
        "RegisterScaffold",
        request_id=world.request(),
        title="not used",
    )
    assert made.key == "SCF@A"
    assert world.rows("SELECT key, title FROM cur_core_record WHERE id = :i", i=made.stream_id) == [
        {"key": "SCF@A", "title": "Composed title"}
    ]


def seen_by_after(ctx: Ctx[Any]) -> tuple[str, list[str], int]:
    """The target, its events so far and its links, from inside the unit of work."""
    events = ctx.conn.exec_driver_sql(
        f"SELECT event_type FROM events WHERE stream_id = '{ctx.on.id}' ORDER BY seq"
    ).scalars()
    links = ctx.conn.exec_driver_sql(
        f"SELECT count(*) FROM cur_links WHERE from_id = '{ctx.on.id}'"
    ).scalar_one()
    return ctx.on.id, [str(e) for e in events], int(links)


def test_after_runs_last_and_sees_the_target(world: World) -> None:
    seen: list[tuple[str, list[str], int]] = []

    def after(ctx: Ctx[Any]) -> None:
        seen.append(seen_by_after(ctx))

    register = replace(_kit.KIT.command("RegisterScaffold"), hooks=("check", "prepare", "after"))
    real = HOOKS.commands["RegisterScaffold"]
    made = run(
        world,
        table(register, _kit.RegisterScaffold, replace(real, after=after)),
        "uma",
        "RegisterScaffold",
        request_id=world.request(),
        title="A",
    )
    sid = made.stream_id
    assert seen == [(sid, ["Record.Created", "Scaffold.Registered"], 1)]

    design = replace(_kit.KIT.command("DesignScaffold"), hooks=("after",))
    run(
        world,
        table(design, _kit.DesignScaffold, CommandHooks(after=after)),
        "uma",
        "DesignScaffold",
        scaffold=sid,
    )
    assert seen[1][0] == sid
    assert seen[1][1][-2:] == ["Scaffold.Designed", "Workflow.Transitioned"]
