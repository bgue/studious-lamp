"""`tl model` (P2-VP2 S4): register, add-revision, retire, list, show; `tl model scope` the same.

The hook ref `tl_mod_models.cli:model_app` names the group `model`. Each verb builds one command of
``tl_mod_models.commands``, gates it with ``require_command`` and runs its handler on one unit of
work, as the actor's viewer reads. Reads use the signed-in viewer (``session_viewer``). A hidden
record answers as an unknown one (`error: no model <id>`); output is `property: value` lines. An
external address is printed as the record's text and is never fetched.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any

import typer
from pydantic import ValidationError
from tl_adapters.db import DbTarget, open_uow
from tl_cli.derive_support import (
    DEV_ACTOR,
    SOURCE,
    Actor,
    Project,
    acting,
    fail,
    scope_of,
    service_errors,
)
from tl_cli.session import require_command, session_viewer
from tl_core import confidentiality as cf
from tl_core.services.commands import Command, CommandResult
from tl_core.services.queries import get_record
from tl_core.uow import UnitOfWork

from tl_mod_models import views
from tl_mod_models.commands import (
    AddModelRevision,
    AddScope,
    RegisterModel,
    RetireModel,
    RetireScope,
)
from tl_mod_models.module import COMMANDS

model_app = typer.Typer(no_args_is_help=True)
scope_app = typer.Typer(no_args_is_help=True)
model_app.add_typer(scope_app, name="scope")

DOCUMENT = typer.Option("--document", help="The key of the document whose revision files are it.")
LOCATOR = typer.Option("--locator", help="The https address of an external file; never fetched.")
NOTE = typer.Option("--note", help="What changed (an external model).")
REASON = typer.Option("--reason", help="Why it is retired.")


def _build(model: type[Command], **fields: Any) -> Command:
    """The command with ``fields``; a value the model refuses is a usage error (exit 2)."""
    try:
        return model(**fields)
    except ValidationError as exc:
        message = str(exc.errors()[0]["msg"]).removeprefix("Value error, ")
        raise typer.BadParameter(message) from None


def _run(
    db: DbTarget, actor: str, build: Callable[[UnitOfWork, str, cf.Viewer], Command]
) -> CommandResult:
    """Build the command on the ledger, gate it with the module role, run its handler as the
    actor's viewer; one write."""
    who = acting(db, actor)
    with service_errors(), open_uow(db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), who)
        command = build(uow, who, viewer)
        require_command(uow, command)
        handler = next(c.handler for c in COMMANDS if c.model is type(command))
        with cf.use_viewer(viewer):
            return handler(uow, command)


def _id_of(
    uow: UnitOfWork, scope: str, key: str | None, viewer: cf.Viewer, what: str
) -> str | None:
    """The id of the record ``key`` names, as ``viewer`` reads it; none given is none. A hidden
    or absent record is `error: no <what> <key>`, the same text."""
    if key is None:
        return None
    with cf.use_viewer(viewer):
        row = get_record(uow, scope, key)
    if row is None:
        fail(f"no {what} {key}")
    return str(row["id"])


def _place(document: str | None, locator: str | None) -> str:
    if (document is None) == (locator is None):
        raise typer.BadParameter("give --document KEY or --locator URL, one of the two")
    return "stored" if document is not None else "external"


def _write(
    ctx: typer.Context,
    project: str,
    actor: str,
    word: str,
    model: type[Command],
    refs: dict[str, tuple[str | None, str]] | None = None,
    **fields: Any,
) -> None:
    """Run one write and print `<word> <id>`. ``refs`` maps a field to the key and kind of a
    record that is resolved as the actor reads it (`document_id`, `link_id`)."""
    scope = scope_of(project)

    def build(uow: UnitOfWork, who: str, viewer: cf.Viewer) -> Command:
        ids = {f: _id_of(uow, scope, key, viewer, what) for f, (key, what) in (refs or {}).items()}
        return _build(model, actor=who, source=SOURCE, scope=scope, **ids, **fields)

    typer.echo(f"{word} {_run(ctx.obj, actor, build).stream_id}")


@model_app.command("register")
def model_register(
    ctx: typer.Context,
    title: Annotated[str, typer.Argument(help="The title, at most 120 characters.")],
    project: Project,
    document: Annotated[str | None, DOCUMENT] = None,
    locator: Annotated[str | None, LOCATOR] = None,
    note: Annotated[str | None, NOTE] = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Register a model, stored (`--document`) or external (`--locator`).

    Prints `registered <id>`.
    """
    _write(
        ctx, project, actor, "registered", RegisterModel, {"document_id": (document, "document")},
        title=title, storage=_place(document, locator), locator=locator, note=note,
    )  # fmt: skip


@model_app.command("add-revision")
def model_add_revision(
    ctx: typer.Context,
    model_id: Annotated[str, typer.Argument(help="The model id (from `list`).")],
    project: Project,
    locator: Annotated[str, LOCATOR],
    note: Annotated[str | None, NOTE] = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Record a new address of an external model; a new address is a new revision."""
    _write(
        ctx, project, actor, "revision", AddModelRevision,
        model_id=model_id, locator=locator, note=note,
    )  # fmt: skip


@model_app.command("retire")
def model_retire(
    ctx: typer.Context,
    model_id: Annotated[str, typer.Argument(help="The model id.")],
    project: Project,
    reason: Annotated[str, REASON],
    actor: Actor = DEV_ACTOR,
) -> None:
    """Take a model out of use; its scopes answer as retired. Prints `retired <id>`."""
    _write(ctx, project, actor, "retired", RetireModel, model_id=model_id, reason=reason)


def _read[T](db: DbTarget, actor: str, project: str, read: Callable[..., T]) -> T:
    """``read(conn, scope, viewer=...)`` as the signed-in viewer on a read-only unit of work."""
    acting(db, actor)
    viewer, scope = session_viewer(db), scope_of(project)
    with service_errors(), open_uow(db, readonly=True) as uow:
        return read(uow.conn(), scope, viewer=viewer)


@model_app.command("list")
def model_list(ctx: typer.Context, project: Project, actor: Actor = DEV_ACTOR) -> None:
    """List the models: `models: <n>`, then id, state, storage, revisions, scopes and title."""
    rows = _read(ctx.obj, actor, project, views.list_models)
    typer.echo(f"models: {len(rows)}")
    for r in rows:
        line = f"{r.id}  {r.lifecycle}  {r.storage}  {r.revisions}  {r.scopes}  {r.title}"
        typer.echo(_noticed(line, r))


def _noticed(line: str, row: Any) -> str:
    """A list line, with the row's notice at its end when the row has one."""
    return line if row.notice is None else f"{line}  [{row.notice}]"


def _show(fields: tuple[str, ...], row: Any) -> None:
    for name in fields:
        typer.echo(f"{name}: {getattr(row, name) or '-'}")


@model_app.command("show")
def model_show(
    ctx: typer.Context,
    model_id: Annotated[str, typer.Argument(help="The model id.")],
    project: Project,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Show one model as `property: value` lines, then its revisions.

    An unknown or hidden id is `error: no model <id>`.
    """

    def read(conn: Any, scope: str, *, viewer: cf.Viewer) -> Any:
        row = views.get_model(conn, scope, model_id, viewer=viewer)
        return row, views.revisions_of(conn, scope, model_id, viewer=viewer) if row else []

    row, revisions = _read(ctx.obj, actor, project, read)
    if row is None:
        fail(f"no model {model_id}")
    _show(("id", "title", "storage", "document_id", "lifecycle", "registered_by"), row)
    typer.echo(f"registered_at: {row.registered_at}")
    if row.retire_reason:
        typer.echo(f"retire_reason: {row.retire_reason}")
    if row.notice is not None:
        typer.echo(f"notice: {row.notice}")
    for rev in revisions:
        typer.echo(f"revision {rev.seq}: {rev.locator}  {rev.note or '-'}")


@scope_app.command("add")
def scope_add(
    ctx: typer.Context,
    model_id: Annotated[str, typer.Argument(help="The model id.")],
    title: Annotated[str, typer.Argument(help="The scope title, at most 120 characters.")],
    project: Project,
    document: Annotated[str | None, DOCUMENT] = None,
    locator: Annotated[str | None, LOCATOR] = None,
    link: Annotated[str | None, typer.Option("--link", help="The key of the record it is.")] = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Add a scope to a model, stored (`--document`) or external (`--locator`)."""
    refs = {"document_id": (document, "document"), "link_id": (link, "record")}
    _write(
        ctx, project, actor, "added", AddScope, refs,
        model_id=model_id, title=title, storage=_place(document, locator), locator=locator,
    )  # fmt: skip


@scope_app.command("retire")
def scope_retire(
    ctx: typer.Context,
    scope_id: Annotated[str, typer.Argument(help="The scope id.")],
    project: Project,
    reason: Annotated[str, REASON],
    actor: Actor = DEV_ACTOR,
) -> None:
    """Take a scope out of use. Prints `retired <id>`."""
    _write(ctx, project, actor, "retired", RetireScope, scope_id=scope_id, reason=reason)


@scope_app.command("list")
def scope_list(
    ctx: typer.Context,
    project: Project,
    model: Annotated[str | None, typer.Option("--model", help="Only this model's.")] = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """List the scopes: `scopes: <n>`, then id, state, storage, model and title."""

    def read(conn: Any, scope: str, *, viewer: cf.Viewer) -> Any:
        return views.list_scopes(conn, scope, model, viewer=viewer)

    rows = _read(ctx.obj, actor, project, read)
    typer.echo(f"scopes: {len(rows)}")
    for r in rows:
        line = f"{r.id}  {r.lifecycle}  {r.storage}  {r.model_id}  {r.title}"
        typer.echo(_noticed(line, r))


@scope_app.command("show")
def scope_show(
    ctx: typer.Context,
    scope_id: Annotated[str, typer.Argument(help="The scope id.")],
    project: Project,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Show one scope as `property: value` lines.

    An unknown or hidden id is `error: no scope <id>`.
    """

    def read(conn: Any, scope: str, *, viewer: cf.Viewer) -> Any:
        return views.get_scope(conn, scope, scope_id, viewer=viewer)

    row = _read(ctx.obj, actor, project, read)
    if row is None:
        fail(f"no scope {scope_id}")
    _show(("id", "title", "model_id", "storage", "document_id", "locator", "link_id"), row)
    typer.echo(f"lifecycle: {row.lifecycle}")
    if row.notice is not None:
        typer.echo(f"notice: {row.notice}")
