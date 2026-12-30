"""`tl assign ls|show-assignment|today` (P2-RT1-T4): the assignment reads, one view call each.

The hook ref `tl_mod_assign.cli:assign_app` names the group `assign`. The verbs here are read only;
``list``, ``show`` and the crew verbs of the same group come from the crew's declaration
(``tl_cli.kit_group``), which adds none of them when a verb exists twice.
Each first checks the access word `assign.view` on the project for the actor (`--actor`, default
the dev actor); a refusal is `error: forbidden: ...`. The read then goes through
``tl_mod_assign.views`` with the session's viewer, so a hidden assignment is absent from a list, its
total and a show, and answers the same as a missing key. Dates are checked here, so the view's
``ValueError`` never reaches the terminal. No output carries an id or a hash.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated

import typer
from tl_adapters.db import DbTarget, open_uow
from tl_cli.derive_support import DEV_ACTOR, acting, cell, fail, scope_of, service_errors
from tl_cli.session import session_viewer
from tl_core import sitetime
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.confidentiality import Viewer
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow

from tl_mod_assign import views
from tl_mod_assign.names import VIEW

assign_app = typer.Typer(no_args_is_help=True)

#: The access word of every assignment read, and the module it is declared on.
VIEW_WORD = VIEW
ACCESS_MODULE = "assign"
#: The default and the most rows the list prints.
LIST_LIMIT = 200
DAY_SHAPE = re.compile(r"\d{4}-\d{2}-\d{2}")

Actor = Annotated[
    str,
    typer.Option("--actor", help="The actor whose access words gate the read (default dev)."),
]


def require_view(uow: UnitOfWork, scope: str, actor: str) -> None:
    """The entry check of every assignment read: ``actor`` holds ``assign.view`` on the project."""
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


def day_option(value: str | None, param: str) -> str | None:
    """``value`` as a day (``YYYY-MM-DD``), or a usage error; ``None`` stays ``None``."""
    if value is None:
        return None
    if DAY_SHAPE.fullmatch(value):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    raise typer.BadParameter("must be a day, YYYY-MM-DD", param_hint=param)


def assignment_line(r: views.AssignmentRow) -> str:
    """The one line of a list: key, state, assignee, window, line count, traveler key."""
    return (
        f"{r.key}  {r.state}  {cell(r.assignee_name, 200)}  {r.window_start} to {r.window_end}  "
        f"{r.lines_total} lines  {cell(r.traveler_key)}"
    )


def line_lines(lines: list[views.LineRow]) -> list[str]:
    """The indented lines of an assignment: number, step name or text, state, quantity and unit."""
    return [
        f"  {line.line_no}  {cell(line.step_name or line.text, 120)}  "
        f"{cell(line.step_state)}  {cell(line.qty)} {cell(line.unit)}"
        for line in lines
    ]


@assign_app.command("ls")
def assign_ls(
    ctx: typer.Context,
    project: Annotated[str, typer.Option("--project", help="Project ID; scope project:<ID>.")],
    actor: Actor = DEV_ACTOR,
    state: Annotated[
        str | None,
        typer.Option("--state", help=f"One of {', '.join(views.STATES)}."),
    ] = None,
    assignee: Annotated[str | None, typer.Option("--assignee", help="Only this user:X.")] = None,
    on: Annotated[
        str | None, typer.Option("--on", help="Only assignments whose window holds this day.")
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", min=1, help="The most rows to list (default 200).")
    ] = LIST_LIMIT,
) -> None:
    """List the assignments of the project by key.

    `assignments: <total>`, then `<key>  <state>  <assignee>  <start> to <end>  <n> lines` and the
    traveler key for each, `-` for none.
    """
    if state is not None and state not in views.STATES:
        raise typer.BadParameter(
            f"must be one of {', '.join(views.STATES)}", param_hint="'--state'"
        )
    day = day_option(on, "'--on'")
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    _, viewer = enter(db, scope, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        page = views.assignment_list(
            uow.conn(), scope, state=state, assignee_id=assignee, on=day, limit=limit, viewer=viewer
        )
    typer.echo(f"assignments: {page.total}")
    for r in page.rows:
        typer.echo(assignment_line(r))


@assign_app.command("show-assignment")
def assign_show_assignment(
    ctx: typer.Context,
    key: Annotated[str, typer.Argument(help="The assignment key, for example P123-ASG-0001.")],
    project: Annotated[str, typer.Option("--project", help="Project ID; scope project:<ID>.")],
    actor: Actor = DEV_ACTOR,
) -> None:
    """Show one assignment and its lines. An absent or hidden one is `error: no assignment KEY`."""
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    _, viewer = enter(db, scope, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        found = views.assignment_detail(uow.conn(), scope, key, viewer=viewer)
    if found is None:
        fail(f"no assignment {key}")
    for line in assignment_lines(found):
        typer.echo(line)


def assignment_lines(found: views.AssignmentDetail) -> list[str]:
    """The property lines of one assignment, then its indented lines."""
    r = found.row
    head = [
        f"assignment {r.key}",
        f"state  {r.state}",
        f"assignee  {cell(r.assignee_name, 200)}",
        f"window  {r.window_start} to {r.window_end}",
        f"shift  {cell(r.shift, 120)}",
        f"place  {cell(r.place, 200)}",
        f"offered by  {cell(found.offered_by, 120)}",
        f"accepted  {cell(found.accepted_at)}",
        f"done  {cell(found.done_at)}",
        f"confirmed  {cell(found.confirmed_by, 120)}  {cell(found.confirmed_at)}",
        f"cancelled  {cell(found.cancel_reason, 300)}",
    ]
    if found.decline_reason:
        head.append(f"declined  {cell(found.decline_reason, 300)}")
    if found.counter_start:
        head.append(f"counter  {found.counter_start} to {found.counter_end}")
        if found.counter_shift:
            head.append(f"counter shift  {cell(found.counter_shift, 120)}")
        head.append(f"counter reason  {cell(found.counter_reason, 300)}")
    if found.reassigned_from_key:
        head.append(f"reassigned from  {found.reassigned_from_key}")
    if found.on_the_way_at:
        head.append(f"on the way  {cell(found.on_the_way_at)}")
    if found.on_site_at:
        head.append(f"on site  {cell(found.on_site_at)}")
    if found.missed_reason:
        head.append(f"missed  {cell(found.missed_reason, 300)}")
    return head + line_lines(found.lines)


@assign_app.command("today")
def assign_today(
    ctx: typer.Context,
    project: Annotated[str, typer.Option("--project", help="Project ID; scope project:<ID>.")],
    actor: Actor = DEV_ACTOR,
    day: Annotated[
        str | None,
        typer.Option("--day", help="The day, YYYY-MM-DD (default today)."),
    ] = None,
) -> None:
    """The open assignments of the actor whose window holds the day, each with its lines."""
    chosen = day_option(day, "'--day'")
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    checked, viewer = enter(db, scope, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        on = chosen or sitetime.site_day(uow.conn(), scope, utcnow()).isoformat()
        found = views.my_work_today(uow.conn(), scope, checked, on, viewer=viewer)
    typer.echo(f"today: {len(found)}")
    for detail in found:
        typer.echo(assignment_line(detail.row))
        for line in line_lines(detail.lines):
            typer.echo(line)
