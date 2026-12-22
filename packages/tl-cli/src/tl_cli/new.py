"""The `tl new` group: scaffolders for modules, record types and projectors (brief 25.2).

Each subcommand parses the name, asks a planner in ``tl_cli.scaffold`` for the files, and writes
them without overwriting anything. Rules about what a module or record type contains live in the
planners and their templates. Output: one ``created <path>`` line per file, then ``next:`` lines
on stderr. ``--dry-run`` prints ``would create <path>`` and writes nothing. Not yet built, and
recorded as follow-ups: correspondence-domain, action, rule, enricher, connector, report, extractor.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, NoReturn

import typer

from tl_cli.scaffold.engine import (
    Plan,
    ScaffoldError,
    check_plan,
    require_module,
    use_root,
    write_plan,
)
from tl_cli.scaffold.kit_module import kit_command_names, plan_kit_module
from tl_cli.scaffold.module import plan_module
from tl_cli.scaffold.names import (
    NameError_,
    check_event_type,
    parse_module,
    parse_projector,
    parse_record_type,
)
from tl_cli.scaffold.projector import plan_projector
from tl_cli.scaffold.record_type import plan_record_type

app = typer.Typer(
    help="Create a module, a record type or a projector from templates.", no_args_is_help=True
)

RootOption = Annotated[
    Path | None,
    typer.Option("--root", help="Repository root (default: the one around the current directory)."),
]
DryRun = Annotated[bool, typer.Option("--dry-run", help="Print the files; write nothing.")]


def _fail(message: str) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code=1)


def _finish(root: Path, plan: Plan, dry_run: bool) -> None:
    try:
        if dry_run:
            check_plan(root, plan)
            for item in plan.files:
                typer.echo(f"would create {item.path}")
            return
        for path in write_plan(root, plan):
            typer.echo(f"created {path}")
    except ScaffoldError as exc:
        _fail(str(exc))
    for step in plan.next_steps:
        typer.echo(f"next: {step}", err=True)


def core_cli_names() -> frozenset[str]:
    """Every top-level command and group of `tl` (imported late: ``tl_cli.main`` imports this)."""
    from tl_cli.main import app as root

    names = {info.name for info in root.registered_groups if info.name}
    names |= {info.name for info in root.registered_commands if info.name}
    return frozenset(names)


def command_names() -> frozenset[str]:
    """Every command of the core and of the installed modules."""
    from tl_core.modules import core_command_names, module_commands

    return core_command_names() | {row.model.__name__ for row in module_commands()}


@app.command("module")
def new_module(
    name: Annotated[
        str, typer.Argument(help="Module name, lower_snake_case (for example inspection).")
    ],
    root: RootOption = None,
    dry_run: DryRun = False,
    kit: Annotated[
        bool,
        typer.Option("--kit", help="A working module of one record on the module kit (ADR-0046)."),
    ] = False,
) -> None:
    """Create packages/tl-modules/NAME, schema/modules/NAME/module.yaml and docs/modules/NAME/."""
    try:
        module = parse_module(name)
        if module.name in core_cli_names():  # its `<name>` CLI group would shadow a core command
            _fail(f"module name {module.name!r} is a `tl` command or group; choose another name")
        base = use_root(root)
        if kit and (clash := sorted(kit_command_names(module) & command_names())):
            _fail(f"module name {module.name!r} gives the command {clash[0]}, which exists")
        plan = plan_kit_module(module, base) if kit else plan_module(module)
    except (NameError_, ScaffoldError) as exc:
        _fail(str(exc))
    _finish(base, plan, dry_run)


@app.command("record-type")
def new_record_type(
    name: Annotated[str, typer.Argument(help="<module>.<Class>, for example inspection.Weld.")],
    root: RootOption = None,
    dry_run: DryRun = False,
) -> None:
    """Add a record type to an existing module: schema stub, handler, tests and a spec page."""
    try:
        record_type = parse_record_type(name)
        base = use_root(root)
        require_module(base, record_type.module.directory, record_type.module.name)
        plan = plan_record_type(record_type)
    except (NameError_, ScaffoldError) as exc:
        _fail(str(exc))
    _finish(base, plan, dry_run)


@app.command("projector")
def new_projector(
    name: Annotated[
        str, typer.Argument(help="<module>.<name>, for example inspection.weld_counts.")
    ],
    event: Annotated[
        list[str] | None,
        typer.Option("--event", help="Event type the projector handles; repeat for several."),
    ] = None,
    root: RootOption = None,
    dry_run: DryRun = False,
) -> None:
    """Add a projector for a derived table to an existing module: projector, tests, docs."""
    try:
        projector = parse_projector(name)
        events = [check_event_type(item) for item in (event or ["Record.Created"])]
        base = use_root(root)
        require_module(base, projector.module.directory, projector.module.name)
        plan = plan_projector(projector, events)
    except (NameError_, ScaffoldError) as exc:
        _fail(str(exc))
    _finish(base, plan, dry_run)
