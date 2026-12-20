"""The relay commands (P2-FIELD S5, ADR-0038 B): send as text, opt in to relay, opt out of relay.

``RelayThreadMessage`` is a person's act on one of their own thread messages. The handler refuses
anyone who is not a signed-in person (an agent has no way in), then asks the relay path
(``tl_core.channels.relay``) to choose the message and the people, cut the one line, and send within
the caps. The result carries counts by route and reason only; the events appended name no one in the
result. Refusals are fixed texts: the setting off, and one text for everything that may not relay.

``OptInRelay`` and ``OptOutRelay`` change the relay flag of the actor's own bindings
(``Binding.RelayOptedIn`` and ``RelayOptedOut``). Opting in needs an active binding that has opted
in to notices; opting out always works.
"""

from __future__ import annotations

from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core.auth.errors import ForbiddenError
from tl_core.channels.notify.caps import Limits
from tl_core.channels.notify.send import KIND_BY_TYPE, NoticeEnv, link_of
from tl_core.channels.relay import (
    RelayOutcome,
    RelayRefused,
    RelayRequest,
    TextTooLong,
    candidates,
    relay,
    relay_text,
    source_of,
)
from tl_core.channels.relay.plan import KEY_MAX_SEGMENTS, relay_opted_in
from tl_core.services.commands import CommandResult
from tl_core.threads.messages import thread_stream_id, thread_version
from tl_core.uow import UnitOfWork

from tl_mod_channel.commands import OptInRelay, OptOutRelay, RelayThreadMessage
from tl_mod_channel.handlers.common import (
    Row,
    append,
    event,
    load_row,
    own_holder,
    refuse_state,
    refuse_unknown,
    require_company,
    rows_of,
    services,
)
from tl_mod_channel.names import (
    ACTIVE,
    BINDING_RELAY_OPTED_IN,
    BINDING_RELAY_OPTED_OUT,
    CONSENT_OPTED_IN,
)

MSG_WHO: Final = "only a signed-in person sends a message as text"
MSG_OFF: Final = "sending a thread message as text is not switched on for this project"
#: One text for every message and record that may not relay (not the author's, pasted, posted by a
#: channel, retracted, a system line, an agent's, a record above the internal class, a text that
#: does not fit): the cause is never told.
MSG_NOT_RELAYABLE: Final = "that message cannot be sent as text"


class RelayResult(CommandResult):
    """A ``CommandResult`` with the sender's count: texts by route, the others by reason."""

    by_route: dict[str, int] = {}
    not_sent: dict[str, int] = {}


def _count(outcome: RelayOutcome, stream_id: str, key: str, version: int) -> RelayResult:
    return RelayResult(
        stream_id=stream_id,
        key=key,
        version=version,
        events=[],  # the binding streams written are the recipients': never handed to the sender
        by_route=dict(outcome.by_route),
        not_sent=dict(outcome.not_sent),
    )


def _person(conn: Connection, cmd: Any) -> None:
    try:
        own_holder(conn, cmd)
    except ForbiddenError:
        raise ForbiddenError(MSG_WHO) from None


def handle_relay_thread_message(uow: UnitOfWork, cmd: RelayThreadMessage) -> RelayResult:
    conn = uow.conn()
    _person(conn, cmd)
    try:
        source = source_of(
            uow,
            actor=cmd.actor,
            scope=cmd.scope,
            record_id=cmd.record_id,
            message_id=cmd.message_id,
        )
        record = source.record
        assert record.key is not None  # source_of refused a record with none
        max_segments = Limits(conn, record.scope).number(KEY_MAX_SEGMENTS)
        line = relay_text(
            record.key,
            source.message.body,
            link_of(conn, record.scope, record.key),
            max_segments=max_segments,
        )
    except RelayRefused as refused:
        raise refuse_state(MSG_OFF if refused.code == "off" else MSG_NOT_RELAYABLE) from None
    except TextTooLong:
        raise refuse_state(MSG_NOT_RELAYABLE) from None
    svc = services()
    env = NoticeEnv(adapters=svc.adapters(), clock=svc.clock)
    request = RelayRequest(
        record_id=record.id,
        record_key=record.key,
        kind_word=KIND_BY_TYPE.get(record.record_type, "record"),
        scope=record.scope,
        message_id=source.message.message_id,
        sender=cmd.actor,
        line=line,
        correlation_id=cmd.correlation_id,
    )
    chosen = candidates(uow, source, cmd.actor, env.adapters)
    outcome = relay(
        uow, env, request, chosen
    )  # the last write: it sends, and a rollback repeats it
    return _count(
        outcome,
        thread_stream_id(record.id),
        source.message.message_id,
        thread_version(uow, record.id),
    )


# --- the relay opt-in ----------------------------------------------------------------------------


def _own(conn: Connection, cmd: OptInRelay | OptOutRelay) -> list[Row]:
    """The actor's own bindings: the one named (another's is unknown), or every live one."""
    if cmd.binding_id is None:
        found = [r for r in rows_of(conn, account=cmd.actor) if r.live]
        if not found:
            raise refuse_unknown()
        return found
    row = load_row(conn, cmd.binding_id)
    if row is None or row.account != cmd.actor:
        raise refuse_unknown()
    return [row]


def _result(conn: Connection, rows: list[Row], events: list[Any]) -> CommandResult:
    last = rows[-1]
    version = conn.execute(
        text("SELECT version FROM cur_core_record WHERE id = :i"), {"i": last.id}
    ).scalar_one()
    return CommandResult(stream_id=last.id, key=last.key, version=int(version), events=events)


def handle_opt_in_relay(uow: UnitOfWork, cmd: OptInRelay) -> CommandResult:
    conn = uow.conn()
    require_company(cmd)
    own_holder(conn, cmd)
    rows = _own(conn, cmd)
    now = services().clock()
    events: list[Any] = []
    for row in rows:
        takes = row.state == ACTIVE and row.consent == CONSENT_OPTED_IN
        if not takes:
            if cmd.binding_id is not None:
                raise refuse_state()  # named: it cannot take relay now (one fixed refusal)
            continue
        if not relay_opted_in(conn, row.id):  # a STOP since the last opt-in needs a new one
            done = append(uow, cmd, row.id, [event(BINDING_RELAY_OPTED_IN, now, binding_id=row.id)])
            events += list(done.events)
    return _result(conn, rows, events)


def handle_opt_out_relay(uow: UnitOfWork, cmd: OptOutRelay) -> CommandResult:
    conn = uow.conn()
    require_company(cmd)
    own_holder(conn, cmd)
    rows = _own(conn, cmd)
    if cmd.binding_id is not None and not rows[0].live:
        raise refuse_state()
    now = services().clock()
    events: list[Any] = []
    for row in rows:
        if row.live and row.relay_opt_in:
            done = append(
                uow, cmd, row.id, [event(BINDING_RELAY_OPTED_OUT, now, binding_id=row.id)]
            )
            events += list(done.events)
    return _result(conn, rows, events)
