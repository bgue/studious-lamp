"""``tl certified`` (P2-SCH2): the certified schedules, read, and the certify act.

The reads (``ls``, ``show``, ``activities``, ``relationships``) call ``certified`` directly,
embedded as ``tl xer`` does. ``certify`` runs ``CertifyScheduleSnapshot`` through the same access
check that ``tl xer publish`` uses. The rules are the module's; this file parses options, runs one
unit of work and prints. Nothing here is written by a reader, and no output names a database URL.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any, Literal, NamedTuple, cast

import typer
from tl_adapters.db import DbTarget, open_uow
from tl_cli.derive_support import DEV_ACTOR, SOURCE, Actor, Project, acting, cell, service_errors
from tl_cli.session import require_command

from tl_mod_schedule import certified, certified_csv, views
from tl_mod_schedule.handlers.certify import (
    CertifyScheduleSnapshot,
    handle_certify_schedule_snapshot,
)
from tl_mod_schedule.names import CERTIFICATION_MADE

certified_app = typer.Typer(name="certified", help="The certified schedule.", no_args_is_help=True)

#: The formats of ``activities`` and ``relationships``.
FORMATS = ("table", "json", "csv")
#: The one text of a missing certified schedule is the module's (``certified.NOT_FOUND``).
_Number = Annotated[int, typer.Argument(min=1, help="The certification's number in the schedule.")]
_Schedule = Annotated[
    str, typer.Option("--schedule", help="The schedule's code, for example MAIN.")
]
_Limit = Annotated[
    int,
    typer.Option("--limit", min=1, max=certified.MAX_ROWS, help="Rows per page (at most 5000)."),
]
_Offset = Annotated[int, typer.Option("--offset", min=0, help="Rows to skip.")]


@contextmanager
def _usage_errors() -> Iterator[None]:
    """A bad page, status or day is a usage error (exit 2), not a traceback.

    Sits inside ``service_errors`` so a pydantic ``ValidationError`` (a ``ValueError``) still
    reaches it as the CLI's ``error:`` line.
    """
    try:
        yield
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc


def _fact(value: object) -> str:
    """One value on one line: ``-`` for none, whitespace folded, nothing cut."""
    if value is None or value == "":
        return "-"
    return " ".join(str(value).split())


class _Page(NamedTuple):
    total: int
    offset: int
    next_offset: int | None
    rows: list[dict[str, Any]]


def _fetch(
    kind: str, db: DbTarget, scope: str, schedule: str, number: int, limit: int, offset: int
) -> _Page:
    with _usage_errors(), service_errors(), open_uow(db, readonly=True) as uow:
        if kind == "activities":
            table = certified.certified_activities(
                uow.conn(), scope, schedule, number, limit=limit, offset=offset
            )
        else:
            table = certified.certified_relationships(
                uow.conn(), scope, schedule, number, limit=limit, offset=offset
            )
        return _Page(
            table.total, table.offset, table.next_offset, [r.model_dump() for r in table.rows]
        )


def _collect(
    kind: str,
    db: DbTarget,
    scope: str,
    schedule: str,
    number: int,
    *,
    limit: int,
    offset: int,
    every: bool,
) -> _Page:
    """One page, or with ``every`` all of them from the first (one stream)."""
    if not every:
        return _fetch(kind, db, scope, schedule, number, limit, offset)
    rows: list[dict[str, Any]] = []
    start = 0
    while True:
        page = _fetch(kind, db, scope, schedule, number, limit, start)
        rows.extend(page.rows)
        if page.next_offset is None:
            return _Page(page.total, 0, None, rows)
        start = page.next_offset


def _activity_line(r: dict[str, Any]) -> str:
    critical = "critical" if r["critical"] else "-"
    return (
        f"{r['activity_id']}  {cell(r['status'])}  start {cell(r['early_start'])}  "
        f"finish {cell(r['early_finish'])}  float {cell(r['total_float_days'])}  {critical}  "
        f"{cell(r['name'], 60)}"
    )


def _relationship_line(r: dict[str, Any]) -> str:
    return (
        f"{r['pred_activity_id']}  {r['relationship_type']}  {r['succ_activity_id']}  "
        f"lag {r['lag_hours']:g}h"
    )


def _footer(total: int, offset: int, shown: int, next_offset: int | None) -> str | None:
    """The line that ends a page which is not the whole list; ``None`` for the whole list."""
    if offset == 0 and next_offset is None:
        return None
    if shown:
        footer = f"rows {offset + 1}-{offset + shown} of {total}"
    else:
        footer = f"rows 0 of {total}"
    if next_offset is not None:
        footer += f", next --offset {next_offset}"
    return footer


def _table_text(page: _Page, kind: str) -> str:
    """The table: one line a row; a page that is not the whole ends with a footer line."""
    if page.total == 0:
        return "none\n"
    line = _activity_line if kind == "activities" else _relationship_line
    lines = [line(r) for r in page.rows]
    footer = _footer(page.total, page.offset, len(page.rows), page.next_offset)
    if footer is not None:
        lines.append(footer)
    return "\n".join(lines) + "\n"


def _body(page: _Page, kind: str, fmt: str) -> str:
    if fmt == "json":
        return json.dumps(page.rows, ensure_ascii=False, indent=2) + "\n"
    if fmt == "csv":
        columns = (
            certified_csv.ACTIVITY_COLUMNS
            if kind == "activities"
            else (certified_csv.RELATIONSHIP_COLUMNS)
        )
        text_columns = (
            certified_csv.ACTIVITY_TEXT_COLUMNS
            if kind == "activities"
            else certified_csv.RELATIONSHIP_TEXT_COLUMNS
        )
        return certified_csv.csv_text(columns, page.rows, text_columns)
    return _table_text(page, kind)


def _write_out(out: Path, body: str, force: bool, rows: int) -> None:
    """Write the body to ``out``; keep an existing file unless ``force``. Prints the given path."""
    try:
        with out.open("w" if force else "x", encoding="utf-8", newline="") as handle:
            handle.write(body)
    except FileExistsError:
        typer.echo(f"error: {out} exists; give --force to replace it", err=True)
        raise typer.Exit(code=1) from None
    except OSError as exc:
        typer.echo(f"error: cannot write {out}: {exc.strerror}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"wrote {out}  rows {rows}")


def _table_command(
    kind: str,
    ctx: typer.Context,
    project: Project,
    schedule: str,
    number: int,
    fmt: str,
    limit: int,
    offset: int,
    every: bool,
    out: Path | None,
    force: bool,
) -> None:
    if fmt not in FORMATS:
        raise typer.BadParameter(f"--format must be one of {', '.join(FORMATS)}")
    if every and offset:
        raise typer.BadParameter("--all walks every page from the first; drop --offset")
    db: DbTarget = ctx.obj
    page = _collect(
        kind,
        db,
        f"project:{project}",
        schedule,
        number,
        limit=limit,
        offset=offset,
        every=every,
    )
    body = _body(page, kind, fmt)
    if out is not None:
        _write_out(out, body, force, len(page.rows))
        return
    typer.echo(body, nl=False)


# --- the reads -----------------------------------------------------------------------------------


@certified_app.command("ls")
def ls(
    ctx: typer.Context,
    project: Project,
    schedule: Annotated[
        str | None, typer.Option("--schedule", help="Only this schedule's certifications.")
    ] = None,
    kind: Annotated[str | None, typer.Option("--kind", help="Only this kind.")] = None,
    status: Annotated[
        str, typer.Option("--status", help="current, past or all (default current).")
    ] = "current",
    as_of: Annotated[
        str | None,
        typer.Option("--as-of", help="A day, YYYY-MM-DD: what was in force on that day."),
    ] = None,
    limit: _Limit = certified.DEFAULT_ROWS,
    offset: _Offset = 0,
) -> None:
    """List certifications, one line each. With none: `none`."""
    db: DbTarget = ctx.obj
    word = cast(Literal["current", "past", "all"], status)
    with _usage_errors(), service_errors(), open_uow(db, readonly=True) as uow:
        listing = certified.certified_list(
            uow.conn(),
            f"project:{project}",
            schedule=schedule,
            kind=kind,
            status=word,
            as_of=as_of,
            limit=limit,
            offset=offset,
        )
    if listing.total == 0:
        typer.echo("none")
        return
    for r in listing.rows:
        typer.echo(
            f"{r.key}  {r.kind}  {r.status}  snapshot {r.snapshot_number}  "
            f"data {cell(r.data_date)}  by {cell(r.certified_by)}  {cell(r.certified_at)}  "
            f"{cell(r.note, 40)}"
        )
    footer = _footer(listing.total, listing.offset, len(listing.rows), listing.next_offset)
    if footer is not None:
        typer.echo(footer)


@certified_app.command("show")
def show(
    ctx: typer.Context,
    project: Project,
    schedule: Annotated[str, typer.Argument(help="The schedule's code, for example MAIN.")],
    number: _Number,
) -> None:
    """Show one certification: `property: value` lines, both hashes and both table paths."""
    db: DbTarget = ctx.obj
    with service_errors(), open_uow(db, readonly=True) as uow:
        header = certified.certified_header(uow.conn(), f"project:{project}", schedule, number)
    for name, value in header.model_dump().items():
        typer.echo(f"{name}: {_fact(value)}")


@certified_app.command("activities")
def activities(
    ctx: typer.Context,
    project: Project,
    schedule: Annotated[str, typer.Argument(help="The schedule's code, for example MAIN.")],
    number: _Number,
    fmt: Annotated[str, typer.Option("--format", help="table, json or csv.")] = "table",
    limit: _Limit = certified.DEFAULT_ROWS,
    offset: _Offset = 0,
    every: Annotated[bool, typer.Option("--all", help="Every page, one stream.")] = False,
    out: Annotated[
        Path | None, typer.Option("--out", help="Write the file instead of printing.")
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Replace --out if it exists.")] = False,
) -> None:
    """The activities of a certification (default: a table, 1000 rows a page)."""
    _table_command(
        "activities", ctx, project, schedule, number, fmt, limit, offset, every, out, force
    )


@certified_app.command("relationships")
def relationships(
    ctx: typer.Context,
    project: Project,
    schedule: Annotated[str, typer.Argument(help="The schedule's code, for example MAIN.")],
    number: _Number,
    fmt: Annotated[str, typer.Option("--format", help="table, json or csv.")] = "table",
    limit: _Limit = certified.DEFAULT_ROWS,
    offset: _Offset = 0,
    every: Annotated[bool, typer.Option("--all", help="Every page, one stream.")] = False,
    out: Annotated[
        Path | None, typer.Option("--out", help="Write the file instead of printing.")
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Replace --out if it exists.")] = False,
) -> None:
    """The relationships of a certification (default: a table, 1000 rows a page)."""
    _table_command(
        "relationships", ctx, project, schedule, number, fmt, limit, offset, every, out, force
    )


# --- the act -------------------------------------------------------------------------------------


@certified_app.command("certify")
def certify(
    ctx: typer.Context,
    number: Annotated[
        int, typer.Argument(min=1, help="The snapshot's number within the schedule.")
    ],
    project: Project,
    schedule: _Schedule,
    kind: Annotated[str, typer.Option("--kind", help="A word of schedule.certification_kinds.")],
    note: Annotated[str | None, typer.Option("--note", help="A note for the record.")] = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Certify a published snapshot as one kind (controller). Prints `certified <key> <kind>`."""
    db: DbTarget = ctx.obj
    scope = f"project:{project}"
    with service_errors():
        # the number resolves as tl xer publish resolves it: the module's own texts
        with open_uow(db, readonly=True) as uow:
            found = views.find_schedule(uow.conn(), scope, schedule)
            snapshot = views.find_snapshot(uow.conn(), found, number)
        with open_uow(db) as uow:
            command = CertifyScheduleSnapshot(
                actor=acting(db, actor),
                source=SOURCE,
                scope=scope,
                snapshot_id=snapshot.id,
                kind=kind,
                note=note,
            )
            require_command(uow, command)
            made = handle_certify_schedule_snapshot(uow, command)
    stored = next(
        (e.payload.get("kind") for e in made.events if e.event_type == CERTIFICATION_MADE), kind
    )
    typer.echo(f"certified {made.key} {stored}")
