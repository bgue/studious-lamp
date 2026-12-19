"""OptOut, OptIn, SetNoticesOnly and EndBinding: a person changes their own binding.

``OptOut`` and ``OptIn`` act on one of the actor's own live bindings (``binding_id``) or, with none
named, on every one that the change moves. ``SetNoticesOnly`` is the actor's own and for an active
binding only (a crew phone: notices go out, nothing that arrives acts as the person). ``EndBinding``
needs ``channel.bind`` for the actor's own binding and ``channel.end`` for another account's; a
binding the actor may not end answers as one that does not exist.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import text
from tl_core.auth.access_words import table_word
from tl_core.services.commands import CommandResult
from tl_core.uow import UnitOfWork
from tl_core.webhooks.base import iso_z

from tl_mod_channel.commands import EndBinding, OptIn, OptOut, SetNoticesOnly
from tl_mod_channel.handlers.common import (
    Row,
    append,
    event,
    guard,
    holds_word,
    load_row,
    own_holder,
    refuse_state,
    refuse_unknown,
    require_company,
    rows_of,
    services,
    set_purge,
    setting,
)
from tl_mod_channel.handlers.proof import tell_change
from tl_mod_channel.names import (
    ACTIVE,
    BINDING_ENDED,
    BINDING_NOTICES_ONLY,
    END,
)
from tl_mod_channel.optout import apply_opt_in, apply_opt_out


def _own(conn: Any, cmd: Any, binding_id: str | None) -> list[Row]:
    """The actor's own bindings: the one named (another's is unknown), or all live."""
    if binding_id is None:
        found = [r for r in rows_of(conn, account=cmd.actor) if r.live]
        if not found:
            raise refuse_unknown()
        return found
    row = load_row(conn, binding_id)
    if row is None or row.account != cmd.actor:
        raise refuse_unknown()
    return [row]


def _result(conn: Any, rows: list[Row], events: list[Any]) -> CommandResult:
    last = rows[-1]
    version = conn.execute(
        text("SELECT version FROM cur_core_record WHERE id = :i"), {"i": last.id}
    ).scalar_one()
    return CommandResult(stream_id=last.id, key=last.key, version=int(version), events=events)


def handle_opt_out(uow: UnitOfWork, cmd: OptOut) -> CommandResult:
    conn = uow.conn()
    require_company(cmd)
    own_holder(conn, cmd)
    rows = _own(conn, cmd, cmd.binding_id)
    if cmd.binding_id is not None and not rows[0].live:
        raise refuse_state()  # the person named an ended binding: one fixed refusal
    events: list[Any] = []
    for row in rows:
        events += apply_opt_out(uow, row.id, cmd.reason, cmd).events
    return _result(conn, rows, events)


def handle_opt_in(uow: UnitOfWork, cmd: OptIn) -> CommandResult:
    conn = uow.conn()
    require_company(cmd)
    own_holder(conn, cmd)
    rows = _own(conn, cmd, cmd.binding_id)
    events: list[Any] = []
    for row in rows:
        if cmd.binding_id is None and row.state not in (ACTIVE, "notices_only"):
            continue  # a pending binding has nothing to opt in to yet
        events += apply_opt_in(uow, row.id, cmd).events
    return _result(conn, rows, events)


def handle_set_notices_only(uow: UnitOfWork, cmd: SetNoticesOnly) -> CommandResult:
    conn = uow.conn()
    now = services().clock()
    require_company(cmd)
    own_holder(conn, cmd)
    (row,) = _own(conn, cmd, cmd.binding_id)
    if row.state != ACTIVE:
        raise refuse_state()
    guard(row, BINDING_NOTICES_ONLY)
    done = append(uow, cmd, row.id, [event(BINDING_NOTICES_ONLY, now, binding_id=row.id)])
    return CommandResult(
        stream_id=row.id, key=row.key, version=done.new_version, events=list(done.events)
    )


def handle_end_binding(uow: UnitOfWork, cmd: EndBinding) -> CommandResult:
    conn = uow.conn()
    now = services().clock()
    require_company(cmd)
    holder = own_holder(conn, cmd)
    row = load_row(conn, cmd.binding_id)
    if row is None:
        raise refuse_unknown()
    own = row.account == cmd.actor
    if not own and not holds_word(conn, holder, cmd.scope, table_word(END)):
        raise refuse_unknown()  # hidden equals missing: a colleague's binding is not there
    guard(row, BINDING_ENDED)
    events = tell_change(uow, cmd, row)
    reason = "self" if own else "admin"
    done = append(uow, cmd, row.id, [event(BINDING_ENDED, now, binding_id=row.id, reason=reason)])
    conn.execute(text("DELETE FROM ch_proof WHERE binding_id = :b"), {"b": row.id})
    days = int(setting(conn, "channel.retention_days"))
    set_purge(conn, row.id, iso_z(now + timedelta(days=days)))
    return CommandResult(
        stream_id=row.id, key=row.key, version=done.new_version, events=[*events, *done.events]
    )
