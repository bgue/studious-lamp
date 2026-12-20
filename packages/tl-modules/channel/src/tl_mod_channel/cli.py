"""`tl channel bindings` and `tl channel status` (P2-FIELD T11): the reads of the channel module.

The hook ref `tl_mod_channel.cli:channel_app` names the group `channel`. Both verbs are reads.
``bindings`` lists the caller's own bindings (``views.own_bindings``), or every binding with
``--all`` (``views.all_bindings``, admin only). ``status`` prints an admin's counts for the company
(``report.status``). No output carries an address, a code, a hash, a binding id, a record id or a
record key: a view holds a kind and a masked tail only.
"""

from __future__ import annotations

from typing import Annotated

import typer
from tl_adapters.db import DbTarget, open_uow
from tl_cli.derive_support import DEV_ACTOR, acting, cell, fail, service_errors
from tl_core.auth.errors import ForbiddenError

from tl_mod_channel import report, views
from tl_mod_channel.cli_relay import relay_app
from tl_mod_channel.handlers.common import services

channel_app = typer.Typer(no_args_is_help=True)
channel_app.add_typer(relay_app, name="relay")

Actor = Annotated[
    str,
    typer.Option("--actor", help="The actor whose bindings or counts are read (default dev)."),
]


def _tail(value: str | None) -> str:
    return "-" if value is None else value


@channel_app.command("bindings")
def channel_bindings(
    ctx: typer.Context,
    all_bindings: Annotated[
        bool, typer.Option("--all", help="Every binding, with the account first (admin only).")
    ] = False,
    actor: Actor = DEV_ACTOR,
) -> None:
    """List your bindings: `bindings: <n>`, then one line per binding.

    Each line is `<adapter>  <kind>  <masked tail>  <state>  <consent>  relay <on|off>`, with
    `<account>` first under `--all`. An address is never printed, only its last two characters.
    """
    db: DbTarget = ctx.obj
    checked = acting(db, actor)
    with service_errors(), open_uow(db, readonly=True) as uow:
        conn = uow.conn()
        if all_bindings:
            try:
                rows = views.all_bindings(conn, checked)
            except ForbiddenError as exc:
                fail(f"forbidden: {exc}")
        else:
            rows = views.own_bindings(conn, checked)
    typer.echo(f"bindings: {len(rows)}")
    for r in rows:
        parts = [cell(r.account, 40)] if all_bindings else []
        parts += [
            cell(r.adapter, 40),
            cell(r.address_kind, 40),
            _tail(r.masked_tail),
            r.state,
            r.consent,
            f"relay {'on' if r.relay_opt_in else 'off'}",
        ]
        typer.echo("  ".join(parts))


@channel_app.command("status")
def channel_status(ctx: typer.Context, actor: Actor = DEV_ACTOR) -> None:
    """The company's counts for this month (admin only).

    `month: YYYY-MM`, `bindings: active <n>  notices_only <n>  pending <n>  ended <n>`,
    `notices this month: <n>` with `  <class> <state> <n>` per pair present, `<kind>: <n> units`
    per kind, `volume cap: <n> units`, and `spend this month: $<usd> of $<cap>` (or `of no cap`).
    The month is the injected clock's.
    """
    db: DbTarget = ctx.obj
    checked = acting(db, actor)
    month = services().clock().strftime("%Y-%m")
    with service_errors(), open_uow(db, readonly=True) as uow:
        try:
            st = report.status(uow.conn(), checked, month)
        except ForbiddenError as exc:
            fail(f"forbidden: {exc}")
    b = st.bindings
    typer.echo(f"month: {st.month}")
    typer.echo(
        f"bindings: active {b['active']}  notices_only {b['notices_only']}  "
        f"pending {b['pending']}  ended {b['ended']}"
    )
    typer.echo(f"notices this month: {sum(n for _, _, n in st.notices)}")
    for notice_class, state, n in st.notices:
        typer.echo(f"  {cell(notice_class, 40)} {cell(state, 40)} {n}")
    for kind, units in st.units:
        typer.echo(f"{cell(kind, 40)}: {units} units")
    typer.echo(f"volume cap: {'no cap' if st.volume_cap is None else st.volume_cap} units")
    cap = "no cap" if st.spend_cap is None else f"${st.spend_cap:.2f}"
    typer.echo(f"spend this month: ${report.dollars(st.spend_micro)} of {cap}")
