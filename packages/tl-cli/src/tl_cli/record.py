"""The `tl record` group: create, show, and void core.Record rows in a project scope (brief 5.1)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, NoReturn

import click
import typer
from pydantic import ValidationError
from tl_adapters.db import DbTarget, open_uow
from tl_core import shown_state
from tl_core.intent import IntentInvalid, IntentReferenceUnknown
from tl_core.ledger import ConcurrencyError, canonical_json
from tl_core.services.commands import CreateRecord, VoidRecord
from tl_core.services.errors import ServiceError
from tl_core.services.queries import get_record
from tl_core.services.records import handle_create_record, handle_void_record

from tl_cli.intent_flags import (
    GoalRefOpt,
    NextOpt,
    TowardOpt,
    WhyOpt,
    parse_intent_flags,
    run_with_intent,
)

app = typer.Typer(help="Create, show, and void records.", no_args_is_help=True)

_DEFAULT_ACTOR = "user:dev"
_SHOWN_FIELDS = (
    "id",
    "key",
    "type",
    "scope",
    "title",
    "description",
    "status",
    "version",
    "voided",
    "conformance",
    "created_at",
    "updated_at",
)


def _fail(message: str) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code=1)


@contextmanager
def _service_errors() -> Iterator[None]:
    """Turn a service, concurrency, or input-validation failure into `error:` on stderr, exit 1."""
    try:
        yield
    except (
        ServiceError,
        ConcurrencyError,
        IntentInvalid,
        IntentReferenceUnknown,
        click.UsageError,
    ) as exc:
        _fail(str(exc))
    except ValidationError as exc:
        _fail("; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()))


def _show_value(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _segments(items: list[str] | None) -> dict[str, str]:
    found: dict[str, str] = {}
    for item in items or []:
        name, separator, value = item.partition("=")
        if not separator or not name:
            _fail(f"expected NAME=VALUE for --segment, got {item!r}")
        found[name] = value
    return found


@app.command("create")
def create(
    ctx: typer.Context,
    project: Annotated[
        str,
        typer.Option("--project", help="Project ID; the record goes in scope project:<ID>."),
    ],
    title: Annotated[str, typer.Option("--title", help="Record title.")],
    key: Annotated[
        str | None,
        typer.Option("--key", help="Record key, unique in the project. Default: from numbering."),
    ] = None,
    description: Annotated[
        str | None, typer.Option("--description", help="Optional description.")
    ] = None,
    record_type: Annotated[
        str,
        typer.Option(
            "--type",
            help="Record type: core.Record, or a registered extension type that keeps its "
            "values in the ledger (see tl types ls).",
        ),
    ] = "core.Record",
    segment: Annotated[
        list[str] | None,
        typer.Option(
            "--segment",
            help="NAME=VALUE for a numbering pattern field other than project and type.",
        ),
    ] = None,
    actor: Annotated[str, typer.Option("--actor", help="Actor recorded on events.")] = (
        _DEFAULT_ACTOR
    ),
    why: WhyOpt = None,
    next_items: NextOpt = None,
    toward: TowardOpt = None,
    goal_ref: GoalRefOpt = None,
) -> None:
    """Create a record. Without --key the numbering service allocates one."""
    db: DbTarget = ctx.obj
    with _service_errors():
        intent = parse_intent_flags(why, next_items or [], toward, goal_ref)
    with _service_errors(), open_uow(db) as uow:
        result = run_with_intent(
            uow,
            CreateRecord(
                actor=actor,
                source="cli",
                scope=f"project:{project}",
                record_type=record_type,
                title=title,
                description=description,
                key=key,
                numbering=_segments(segment),
            ),
            handle_create_record,
            intent,
        )
    typer.echo(f"created {result.stream_id}")
    typer.echo(f"key {result.key}")
    typer.echo(f"version {result.version}")


@app.command("show")
def show(
    ctx: typer.Context,
    project: Annotated[
        str,
        typer.Option("--project", help="Project ID; reads scope project:<ID>."),
    ],
    key: Annotated[str, typer.Argument(help="Record key.")],
) -> None:
    """Show the current state of a record."""
    db: DbTarget = ctx.obj
    now = shown_state.utcnow()
    with open_uow(db, readonly=True) as uow:
        row = get_record(uow, f"project:{project}", key)
        if row is not None:
            shown_state.apply_to_envelopes(uow.conn(), [row], now)
    if row is None:
        _fail(f"no record with key {key!r} in project {project!r}")
    for name in _SHOWN_FIELDS:
        typer.echo(f"{name}: {_show_value(row[name])}")
    typer.echo(f"psets: {canonical_json(row['psets'])}")


@app.command("void")
def void(
    ctx: typer.Context,
    project: Annotated[
        str,
        typer.Option("--project", help="Project ID; the record is in scope project:<ID>."),
    ],
    key: Annotated[str, typer.Argument(help="Record key.")],
    reason: Annotated[str, typer.Option("--reason", help="Why the record is voided.")],
    actor: Annotated[str, typer.Option("--actor", help="Actor recorded on events.")] = (
        _DEFAULT_ACTOR
    ),
    why: WhyOpt = None,
    next_items: NextOpt = None,
    toward: TowardOpt = None,
    goal_ref: GoalRefOpt = None,
) -> None:
    """Void a record. Its history stays in the ledger."""
    db: DbTarget = ctx.obj
    scope = f"project:{project}"
    with _service_errors():
        intent = parse_intent_flags(why, next_items or [], toward, goal_ref)
    with _service_errors(), open_uow(db) as uow:
        current = get_record(uow, scope, key)
        if current is None:
            _fail(f"no record with key {key!r} in project {project!r}")
        result = run_with_intent(
            uow,
            VoidRecord(
                actor=actor,
                source="cli",
                scope=scope,
                stream_id=current["id"],
                expected_version=current["version"],
                reason=reason,
            ),
            handle_void_record,
            intent,
        )
    typer.echo(f"voided {result.stream_id}")
    typer.echo(f"version {result.version}")
