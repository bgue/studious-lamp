"""``tl techreg import`` (P2-REGISTER S6b): plan a CSV or XLSX file, and with ``--apply`` write it.

The hook ref ``tl_mod_techreg.cli:techreg_app`` names the group ``techreg``; the kit's verbs join
it. Planning reads as the actor and needs ``techreg.import``, as applying does.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Annotated, Any

import typer
import yaml
from tl_adapters.db import DbTarget, open_uow
from tl_cli.actors import refuse_agent
from tl_cli.derive_support import DEV_ACTOR, SOURCE, Actor, Project, acting, fail, service_errors
from tl_cli.session import require_command
from tl_core import confidentiality as cf

from tl_mod_techreg.commands import ApplyRegisterImport
from tl_mod_techreg.handlers.imports import handle_apply_register_import, make_plan
from tl_mod_techreg.imports.mapping import MappingError, RegisterMapping, parse_mapping
from tl_mod_techreg.imports.plan import Plan
from tl_mod_techreg.imports.reading import read_file, row_word

#: The most warned rows the command lists; the rest it counts.
MAX_WARNED = 1000

techreg_app = typer.Typer(no_args_is_help=True, help="The technical items.")


@techreg_app.callback()
def _group() -> None:
    """The technical items."""


def _mapping(path: Path) -> RegisterMapping:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        raise MappingError(f"{path.name}: cannot read the column map") from None
    return parse_mapping(data)


def _show(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return "-" if value is None else json.dumps(value, sort_keys=True)


def _preview(plan: Plan, word: str) -> None:
    typer.echo("  ".join(f"{name}={count}" for name, count in plan.counts().items()))
    if plan.new:
        kinds = Counter(row.item_type for row in plan.new)
        typer.echo("new by type: " + ", ".join(f"{t} {n}" for t, n in sorted(kinds.items())))
    for row in sorted(plan.new, key=lambda r: r.line):
        broken = "" if row.pattern_code is None else f"  key_status violation ({row.pattern_code})"
        typer.echo(f"+ {row.key}{broken}")
    for change in plan.changed:
        fields = "; ".join(
            f"{name}: {_show(old)} -> {_show(new)}" for name, (old, new) in change.changes.items()
        )
        typer.echo(f"~ {change.key}  {fields}")
    for key in plan.removed:
        typer.echo(f"- {key}")
    warned = plan.nonconforming()
    for row in warned[:MAX_WARNED]:
        typer.echo(f"? {word} {row.line}: {'; '.join(row.warnings)}")
    if len(warned) > MAX_WARNED:
        typer.echo(f"and {len(warned) - MAX_WARNED} more")
    for invalid in plan.invalid:
        typer.echo(f"! {word} {invalid.line}: {'; '.join(invalid.problems)}")


@techreg_app.command("import", help="Compare a file with the register; with --apply, write it.")
def import_items(
    ctx: typer.Context,
    file: Annotated[Path, typer.Argument(help="The CSV or XLSX file.")],
    pack: Annotated[str, typer.Option("--pack", help="The pack, name@version.")],
    mapping: Annotated[Path, typer.Option("--map", help="The column map (YAML) for this file.")],
    project: Project,
    sheet: Annotated[str | None, typer.Option("--sheet", help="The XLSX sheet.")] = None,
    apply: Annotated[
        bool, typer.Option("--apply", help="Write the changes. Without it nothing is written.")
    ] = False,
    skip_invalid: Annotated[
        bool, typer.Option("--skip-invalid", help="Import the valid rows and leave the others out.")
    ] = False,
    actor: Actor = DEV_ACTOR,
) -> None:
    refuse_agent(actor)  # closed to agents (excluded:reserved)
    db: DbTarget = ctx.obj
    who = refuse_agent(acting(db, actor))
    scope = f"project:{project}"
    run = re.sub(r"[^A-Za-z0-9._-]+", "-", file.stem)[:64] or "import"
    probe = ApplyRegisterImport.model_construct(actor=who, source=SOURCE, scope=scope)
    try:
        template = _mapping(mapping)
        rows = read_file(file, sheet)
        with service_errors(), open_uow(db, readonly=True) as uow:
            require_command(uow, probe)
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), who)):
                plan = make_plan(uow.conn(), scope, pack, template, rows).plan
    except MappingError as exc:
        fail(str(exc))
    _preview(plan, row_word(file))
    if not apply:
        typer.echo("dry run: nothing written; add --apply to write")
        return
    with service_errors():
        command = ApplyRegisterImport(
            actor=who,
            source=SOURCE,
            scope=scope,
            pack=pack,
            mapping=template.model_dump(exclude_none=True),
            rows=rows,
            plan_digest=plan.digest(),
            skip_invalid=skip_invalid,
            run=run,
        )
        with open_uow(db) as uow:
            require_command(uow, command)
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), who)):
                handle_apply_register_import(uow, command)
    skipped = len(plan.invalid)
    typer.echo(
        f"applied {run}: created={len(plan.new)}  changed={len(plan.changed)}  skipped={skipped}"
        f"  nonconforming={len(plan.nonconforming())}"
    )
