"""`tl traveler ls|show|preview|due|confirm|refuse|void|reconfigure|location`: the traveler reads,
a person's three acts, and the reconfiguration verbs (P2-RT2A W6d). The reads of a reconfiguration
run as the actor, and so do its act and the place (the due list itself lives in
``tl_mod_route.reconfigure_reads``, which the API route calls too).

The hook ref `tl_mod_route.cli:traveler_app` names the group `traveler`. Each verb first checks the
access word `route.view` on the project for the actor (`--actor`, default the dev actor); a refusal
is `error: forbidden: ...`. A read goes through ``tl_mod_route.views``, so a hidden traveler is
absent from a list, its total and a show, and answers the same as a missing key. An act reads the
traveler as its actor, then runs one command behind the module-role gate; the handler holds every
rule. No output carries an id or a hash, but for the fact event ids `confirm` prints and sends.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Annotated, Any, NoReturn

import typer
from tl_adapters.db import DbTarget, open_uow
from tl_cli.derive_support import (
    DEV_ACTOR,
    SOURCE,
    acting,
    cell,
    fail,
    scope_of,
    service_errors,
)
from tl_cli.session import require_command, session_viewer
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.confidentiality import Viewer, use_viewer, viewer_for_actor
from tl_core.services.commands import Command, CommandResult
from tl_core.uow import UnitOfWork

from tl_mod_route import reconfigure_reads, views
from tl_mod_route.commands import (
    ConfirmStep,
    ReconfigureTraveler,
    RefuseStep,
    SetTravelerLocation,
    VoidTraveler,
)
from tl_mod_route.errors import MSG_NO_STEP
from tl_mod_route.handlers.acts import handle_set_traveler_location, handle_void_traveler
from tl_mod_route.handlers.common import attempt_facts, facts_of
from tl_mod_route.handlers.confirm import handle_confirm_step, handle_refuse_step
from tl_mod_route.handlers.reconfigure import handle_reconfigure_traveler
from tl_mod_route.names import DONE, VIEW
from tl_mod_route.reconfigure_reads import ReconfigurationPreview

traveler_app = typer.Typer(no_args_is_help=True)

#: The access word of every traveler read, and the module it is declared on.
VIEW_WORD = VIEW
ACCESS_MODULE = "route"
#: The default and the most rows the list prints.
LIST_LIMIT = 200

Actor = Annotated[
    str,
    typer.Option("--actor", help="The actor whose access words gate the read (default dev)."),
]


def require_view(uow: UnitOfWork, scope: str, actor: str) -> None:
    """The entry check of every traveler read: ``actor`` holds ``route.view`` on the project."""
    try:
        require_word(
            uow.conn(),
            holder_for_actor(uow.conn(), actor),
            scope=scope,
            module=ACCESS_MODULE,
            word=normalise_word(VIEW_WORD),
            what=VIEW_WORD,
        )
    except ForbiddenError as exc:
        fail(f"forbidden: {exc}")


def enter(db: DbTarget, scope: str, actor: str) -> tuple[str, Viewer]:
    """Check the actor (``acting``) and the view word; return the checked actor and the viewer
    the reads use (the signed-in one)."""
    checked = acting(db, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        require_view(uow, scope, checked)
    return checked, session_viewer(db)


@traveler_app.command("ls")
def traveler_ls(
    ctx: typer.Context,
    project: Annotated[str, typer.Option("--project", help="Project ID; scope project:<ID>.")],
    actor: Actor = DEV_ACTOR,
    state: Annotated[
        str | None, typer.Option("--state", help="Open, In progress, Complete, Closed or Void.")
    ] = None,
    subject: Annotated[
        str | None, typer.Option("--subject", help="Only the travelers of this item key.")
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", min=1, help="The most rows to list (default 200).")
    ] = LIST_LIMIT,
) -> None:
    """List the travelers of the project by key.

    `travelers: <total>`, then `<key>  <state>  <confirmed>/<steps>  <route> v<version>  <item>`
    for each, `-` for none.
    """
    if state is not None and state not in views.STATES:
        raise typer.BadParameter(
            f"must be one of {', '.join(views.STATES)}", param_hint="'--state'"
        )
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    _, viewer = enter(db, scope, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        page = views.traveler_list(
            uow.conn(), scope, state=state, subject_key=subject, limit=limit, viewer=viewer
        )
    typer.echo(f"travelers: {page.total}")
    for r in page.rows:
        typer.echo(
            f"{r.key}  {r.state}  {r.steps_confirmed}/{r.steps_total}  "
            f"{cell(r.route_id, 64)} v{r.route_version}  {cell(r.subject_key)}"
        )


@traveler_app.command("show")
def traveler_show(
    ctx: typer.Context,
    key: Annotated[str, typer.Argument(help="The traveler key, for example P123-TRV-0001.")],
    project: Annotated[str, typer.Option("--project", help="Project ID; scope project:<ID>.")],
    actor: Actor = DEV_ACTOR,
) -> None:
    """Show one traveler and its steps. An absent or hidden traveler is `error: no traveler KEY`."""
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    _, viewer = enter(db, scope, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        found = views.traveler_detail(uow.conn(), scope, key, viewer=viewer, cited=False)
    if found is None:
        fail(f"no traveler {key}")
    r = found.row
    lines = [
        f"traveler {r.key}",
        f"state  {r.state}",
        f"route  {cell(r.route_id, 64)} v{r.route_version} ({cell(r.route_package, 64)})",
        f"item  {cell(r.subject_key)}  {cell(r.subject_title, 200)}",
        f"place  {cell(r.location_ref, 200)}",
        f"steps  {r.steps_confirmed} of {r.steps_total} confirmed",
    ]
    for step in found.steps:
        line = (
            f"  {cell(step.name, 64)}  {step.state}  "
            f"{cell(step.quantity)}/{cell(step.quantity_planned)} {cell(step.unit)}"
        )
        if step.held_reason is not None:
            line += f"  held: {cell(step.held_reason, 200)}"
        if step.refused_reason is not None:
            line += f"  refused: {cell(step.refused_reason, 200)}"
        lines.append(line)
    for line in lines:
        typer.echo(line)


# --- the acts (P2-REGISTER S10) -------------------------------------------------------------------

Key = Annotated[str, typer.Argument(help="The traveler key, for example P123-TRV-0001.")]
StepKey = Annotated[str, typer.Argument(help="The step key, for example fitup.")]
Project = Annotated[str, typer.Option("--project", help="Project ID; scope project:<ID>.")]
Reason = Annotated[str, typer.Option("--reason", help="Why.")]
Yes = Annotated[bool, typer.Option("--yes", help="Do not ask.")]


def _read(uow: UnitOfWork, scope: str, key: str, who: str) -> views.TravelerDetail:
    """The traveler as ``who`` reads it; a hidden one answers as one that does not exist."""
    viewer = viewer_for_actor(uow.conn(), who)
    found = views.traveler_detail(uow.conn(), scope, key, viewer=viewer, cited=False)
    if found is None:
        fail(f"no traveler {key}")
    return found


def _step(found: views.TravelerDetail, step_key: str) -> views.StepRow:
    step = next((s for s in found.steps if s.step_key == step_key), None)
    if step is None:
        fail(MSG_NO_STEP)
    return step


def _run[C: Command](
    db: DbTarget, handler: Callable[[UnitOfWork, C], CommandResult], model: type[C], **fields: Any
) -> int:
    """Gate the command with the module role and run its handler as its actor; one write.
    Returns the traveler's new version."""
    with service_errors(), open_uow(db) as uow:
        with use_viewer(viewer_for_actor(uow.conn(), fields["actor"])):
            command = model(source=SOURCE, **fields)
            require_command(uow, command)
            return handler(uow, command).version


def _covers(counts: Mapping[str, int]) -> str:
    """What the signature covers, as counts."""
    return "covers  " + ", ".join(f"{cell(name, 64)} {n}" for name, n in sorted(counts.items()))


@traveler_app.command("confirm")
def traveler_confirm(
    ctx: typer.Context,
    key: Key,
    step_key: StepKey,
    project: Project,
    yes: Yes = False,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Confirm a recorded step, done by someone else: shows it, asks, then sends what it showed."""
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    who, _ = enter(db, scope, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        found = _read(uow, scope, key, who)
        step = _step(found, step_key)
        if step.state != DONE:
            fail("This step is not waiting for confirmation.")
        facts = attempt_facts(facts_of(uow.conn(), found.row.id), step_key, step.attempt)
    seen = [f.event_id for f in facts]
    lines = [
        f"traveler {found.row.key}",
        f"step  {cell(step.name, 64)} ({cell(step_key, 64)})",
        f"attempt  {step.attempt}",
        f"quantity  {cell(step.quantity)} {cell(step.unit)}",
        f"done at  {cell(step.done_at)}",
        f"done by  {step.recorders}",
        *(["the facts disagree"] if step.disagrees else []),
        *([f"inspection  {cell(step.inspection_key)}"] if step.inspection_key else []),
        *([f"assignment  {cell(step.assignment_key)}"] if step.assignment_key else []),
        f"facts  {' '.join(seen)}",
        *([] if step.attest is None else [_covers(step.attest.counts)]),
    ]
    typer.echo("\n".join(lines))
    if not yes:
        typer.confirm("confirm this step?", abort=True)
    version = _run(
        db, handle_confirm_step, ConfirmStep, actor=who, scope=scope, traveler_id=found.row.id,
        step_key=step_key, attempt=step.attempt, seen_fact_event_ids=seen,
        attest_hash=None if step.attest is None else step.attest.hash,
    )  # fmt: skip
    typer.echo(f"confirmed {found.row.key} {step_key}  version {version}")


@traveler_app.command("refuse")
def traveler_refuse(
    ctx: typer.Context,
    key: Key,
    step_key: StepKey,
    project: Project,
    reason: Reason,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Refuse to confirm a recorded step: the attempt fails and the next one opens."""
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    who, _ = enter(db, scope, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        found = _read(uow, scope, key, who)
    attempt = _step(found, step_key).attempt
    version = _run(
        db, handle_refuse_step, RefuseStep, actor=who, scope=scope, traveler_id=found.row.id,
        step_key=step_key, attempt=attempt, reason=reason,
    )  # fmt: skip
    typer.echo(f"refused {key} {step_key}  attempt {attempt}  version {version}")


@traveler_app.command("void")
def traveler_void(
    ctx: typer.Context,
    key: Key,
    project: Project,
    reason: Reason,
    yes: Yes = False,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Void a traveler that is Open or In progress; asks first."""
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    who, _ = enter(db, scope, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        found = _read(uow, scope, key, who)
    typer.echo(f"traveler {found.row.key}  {found.row.state}")
    typer.echo("The steps confirmed on it stop counting.")
    if not yes:
        typer.confirm("void this traveler?", abort=True)
    version = _run(
        db, handle_void_traveler, VoidTraveler, actor=who, scope=scope, traveler_id=found.row.id,
        reason=reason,
    )  # fmt: skip
    typer.echo(f"voided {found.row.key}  version {version}")


# --- the reconfiguration (P2-RT2A W6d; ADR-0070 d5) ----------------------------------------------

Place = Annotated[str, typer.Argument(help="Where the carried thing is, up to 40 characters.")]
To = Annotated[
    int | None, typer.Option("--to", min=1, help="The route version; the highest when absent.")
]
After = Annotated[str | None, typer.Option("--after", help="The next of the page before.")]
Limit = Annotated[
    int,
    typer.Option(
        "--limit", min=1, max=reconfigure_reads.MAX_DUE, help="Travelers examined (1 to 100)."
    ),
]


def _no_traveler(key: str) -> NoReturn:
    """The answer to a key that names no traveler the viewer may read; a null character is one."""
    fail(f"no traveler {key.replace(chr(0), chr(92) + '0')}")


def _preview(
    db: DbTarget, scope: str, key: str, who: str, target: int | None
) -> tuple[views.TravelerDetail, ReconfigurationPreview]:
    """The traveler as ``who`` reads it, and the preview of the reconfiguration to ``target``
    (the highest version when absent), read as ``who``'s viewer. Writes nothing."""
    if "\x00" in key:
        _no_traveler(key)
    with service_errors(), open_uow(db, readonly=True) as uow:
        with use_viewer(viewer_for_actor(uow.conn(), who)):
            found = _read(uow, scope, key, who)
            delta = reconfigure_reads.preview(uow.conn(), scope, key, target)
    if delta is None:
        _no_traveler(key)
    return found, delta


def _shown(key: str, delta: ReconfigurationPreview) -> None:
    """Print the preview, one labelled line each; ``none`` for an empty list."""

    def names(items: list[str]) -> str:
        return ", ".join(cell(item, 64) for item in items) or "none"

    kept = ", ".join(f"{cell(k.step_key, 64)} ({k.why})" for k in delta.kept) or "none"
    differences = "; ".join(
        f"{cell(d.step_key, 64)} ({', '.join(d.parts)})" for d in delta.differences
    )
    quantities = "; ".join(
        f"{cell(q.step_key, 64)} {cell(q.before)} -> {cell(q.after)} {cell(q.unit)}"
        for q in delta.quantities
    )
    route = "; ".join(
        f"{c.what} {cell(c.before, 64)} -> {cell(c.after, 64)}" for c in delta.route_changes
    )
    lines = [
        f"traveler {key}",
        f"target  {cell(delta.route_package, 64)} v{delta.target_version}",
        f"route changes  {route or 'none'}",
        f"added  {names(delta.added)}",
        f"dropped  {names(delta.dropped)}",
        f"changed  {names(delta.changed)}",
        f"differences  {differences or 'none'}",
        f"planned quantities  {quantities or 'none'}",
        f"kept  {kept}",
        f"inspections to plan  {names(delta.inspections_to_plan)}",
        f"inspections to cancel  {names(delta.inspections_to_cancel)}",
        f"earned before  {cell(delta.earned_before, 200)}",
        f"earned after  {cell(delta.earned_after, 200)}",
        f"completes the traveler  {'yes' if delta.completes else 'no'}",
    ]
    for line in lines:
        typer.echo(line)


@traveler_app.command("preview")
def traveler_preview(
    ctx: typer.Context,
    key: Key,
    project: Project,
    to: To = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Show what reconfiguring the traveler to a route version would do. Writes nothing."""
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    who, _ = enter(db, scope, actor)
    found, delta = _preview(db, scope, key, who, to)
    _shown(found.row.key, delta)


@traveler_app.command("reconfigure")
def traveler_reconfigure(
    ctx: typer.Context,
    key: Key,
    project: Project,
    reason: Reason,
    to: To = None,
    yes: Yes = False,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Move an Open or In progress traveler to a route version and to its subject's values now.

    Shows the preview, asks, then sends the hash of what it showed; a change in between is refused.
    """
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    who, _ = enter(db, scope, actor)
    found, delta = _preview(db, scope, key, who, to)
    _shown(found.row.key, delta)
    if not yes:
        typer.confirm("reconfigure this traveler?", abort=True)
    version = _run(
        db, handle_reconfigure_traveler, ReconfigureTraveler, actor=who, scope=scope,
        traveler_id=found.row.id, target_version=delta.target_version,
        delta_hash=delta.delta_hash, reason=reason,
    )  # fmt: skip
    typer.echo(f"reconfigured {found.row.key}  version {version}")


@traveler_app.command("due")
def traveler_due(
    ctx: typer.Context,
    project: Project,
    after: After = None,
    limit: Limit = 50,
    actor: Actor = DEV_ACTOR,
) -> None:
    """List the Open or In progress travelers that are behind, by key, a page at a time."""
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    who, _ = enter(db, scope, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        with use_viewer(viewer_for_actor(uow.conn(), who)):
            page = reconfigure_reads.due(uow.conn(), scope, after=after, limit=limit)
    for row in page.rows:
        typer.echo(f"{row.key}  {cell(row.subject_key)}  v{row.route_version}  {row.why}")
    if page.next is not None:
        typer.echo(f"next: {page.next}")


@traveler_app.command("location")
def traveler_location(
    ctx: typer.Context,
    key: Key,
    place: Place,
    project: Project,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Say where the carried thing of the traveler is, while it is Open or In progress."""
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    who, _ = enter(db, scope, actor)
    if "\x00" in key:
        _no_traveler(key)
    with service_errors(), open_uow(db, readonly=True) as uow:
        with use_viewer(viewer_for_actor(uow.conn(), who)):
            found = _read(uow, scope, key, who)
    version = _run(
        db, handle_set_traveler_location, SetTravelerLocation, actor=who, scope=scope,
        traveler_id=found.row.id, location_ref=place,
    )  # fmt: skip
    typer.echo(f"located {found.row.key}  place {cell(place, 200)}  version {version}")
