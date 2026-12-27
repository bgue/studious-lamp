"""`tl channel relay` (P2-FIELD S5): send a thread message as text, and the relay opt-in.

``send KEY MESSAGE_ID --project P`` runs ``RelayThreadMessage`` as the actor; ``optin`` and
``optout`` run ``OptInRelay`` and ``OptOutRelay`` on the actor's own bindings. The CLI only builds
the command, gates it with the module word and runs its handler on one unit of work; the relay
path decides. A record the actor cannot read answers as one that does not exist. The count printed
is by route and reason: no name, address or binding id of a recipient.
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
from tl_cli.session import require_command
from tl_cli.subject_gate import require_current_subjects
from tl_core import confidentiality as cf
from tl_core.services.commands import Command, CommandResult
from tl_core.services.queries import get_record
from tl_core.uow import UnitOfWork

from tl_mod_channel.commands import OptInRelay, OptOutRelay, RelayThreadMessage
from tl_mod_channel.handlers.relay import RelayResult
from tl_mod_channel.module import CHANNEL_COMMANDS

relay_app = typer.Typer(no_args_is_help=True, help="Send a thread message as text; relay opt-in.")
Binding = Annotated[
    str | None, typer.Option("--binding", help="One of your own bindings (default: all).")
]


def _run(db: DbTarget, build: Callable[[UnitOfWork], Command]) -> CommandResult:
    """Build the command on the ledger, gate it with the module word, run its handler."""
    with service_errors(), open_uow(db) as uow:
        command = build(uow)
        require_command(uow, command)
        handler = next(c.handler for c in CHANNEL_COMMANDS if c.model is type(command))
        return handler(uow, command)


def _model(model: type[Command], **fields: Any) -> Command:
    try:
        return model(**fields)
    except ValidationError as exc:
        raise typer.BadParameter(str(exc.errors()[0]["msg"])) from None


@relay_app.command("send")
def relay_send(
    ctx: typer.Context,
    key: Annotated[
        str, typer.Argument(help="The key of the record whose thread holds the message.")
    ],
    message: Annotated[str, typer.Argument(help="The id of your own thread message.")],
    project: Project,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Send one of your own thread messages as text to the readers who opted in to relay.

    Prints `relayed <key>  sent <n>`, then one line per route (`  sms <n>`) and one per reason
    a text was not sent (`  not sent: <reason> <n>`).
    """
    db: DbTarget = ctx.obj
    require_current_subjects(db)  # the text goes out of this process
    who = acting(db, actor)
    scope = scope_of(project)

    def build(uow: UnitOfWork) -> Command:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), who)):
            row = get_record(uow, scope, key)
        if row is None:  # absent and hidden answer alike
            fail(f"no record {key}")
        return _model(
            RelayThreadMessage,
            actor=who,
            source=SOURCE,
            scope=scope,
            record_id=str(row["id"]),
            message_id=message,
        )

    result = _run(db, build)
    assert isinstance(result, RelayResult)
    typer.echo(f"relayed {key}  sent {sum(result.by_route.values())}")
    for route, n in sorted(result.by_route.items()):
        typer.echo(f"  {route} {n}")
    for reason, n in sorted(result.not_sent.items()):
        typer.echo(f"  not sent: {reason} {n}")


def _opt(model: type[Command], verb: str, db: DbTarget, who: str, binding: str | None) -> None:
    fields: dict[str, Any] = {} if binding is None else {"binding_id": binding}
    result = _run(
        db,
        lambda _uow: _model(model, actor=who, source=SOURCE, scope="company", **fields),
    )
    typer.echo(f"{verb}  changed {len(result.events)}")


@relay_app.command("optin")
def relay_optin(ctx: typer.Context, binding: Binding = None, actor: Actor = DEV_ACTOR) -> None:
    """Agree that thread messages are relayed to your own active binding (needs notices on).

    Prints `relay on  changed <n>`.
    """
    db: DbTarget = ctx.obj
    _opt(OptInRelay, "relay on", db, acting(db, actor), binding)


@relay_app.command("optout")
def relay_optout(ctx: typer.Context, binding: Binding = None, actor: Actor = DEV_ACTOR) -> None:
    """Withdraw the relay opt-in of your own binding. Prints `relay off  changed <n>`."""
    db: DbTarget = ctx.obj
    _opt(OptOutRelay, "relay off", db, acting(db, actor), binding)
