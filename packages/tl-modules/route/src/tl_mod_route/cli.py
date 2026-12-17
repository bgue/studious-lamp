"""`tl traveler ls|show` (P2-RT1-T4): the traveler reads, one view call each.

The hook ref `tl_mod_route.cli:traveler_app` names the group `traveler`. Both verbs are read only.
Each first checks the access word `route.view` on the project for the actor (`--actor`, default the
dev actor); a refusal is `error: forbidden: ...`. The read then goes through ``tl_mod_route.views``
with the session's viewer, so a hidden traveler is absent from a list, its total and a show, and
answers the same as a missing key. The rules live in the views; this file parses options, runs one
unit of work and prints. No output carries an id or a hash.
"""

from __future__ import annotations

from typing import Annotated

import typer
from tl_adapters.db import DbTarget, open_uow
from tl_cli.derive_support import DEV_ACTOR, acting, cell, fail, scope_of, service_errors
from tl_cli.session import session_viewer
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.confidentiality import Viewer
from tl_core.uow import UnitOfWork

from tl_mod_route import views
from tl_mod_route.names import VIEW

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
        found = views.traveler_detail(uow.conn(), scope, key, viewer=viewer)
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
