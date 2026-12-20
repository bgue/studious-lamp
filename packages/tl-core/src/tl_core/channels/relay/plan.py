"""Who a relay may go to, and what may never relay (ADR-0038 B; README D16, D28).

``source_of`` is the choice: the sender reads the record, the project has relay on, and the message
is the sender's own, written by a person, in the thread (not pasted or posted by a channel, not a
system line, not retracted) of a record at the ``internal`` class. Anything else is one refusal,
:class:`RelayRefused` with the code ``unavailable``; the setting off is ``off``.

``candidates`` is the list a relay may go to, read when the choice is made: every person who reads
the record now, has an active binding that opted in to notices and, separately, to relay, and is not
the sender; one binding each, by the preferred kind. A reader who is not a candidate is not in the
sender's count in any way (README, hidden equals missing). ``send.relay`` judges every candidate
again at send time, so a choice made some time ago never sends to someone who has lost the right
since.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from sqlalchemy import Connection, text

from tl_core.auth.names import actor_for
from tl_core.auth.queries import find_account
from tl_core.channels.notify.classes import PREFERRED_ORDER
from tl_core.channels.notify.send import Bound, binding
from tl_core.channels.types import ChannelAdapter
from tl_core.confidentiality import LOWEST, is_hidden
from tl_core.settings.resolver import value_of
from tl_core.threads.config import threads_enabled
from tl_core.threads.messages import MessageRow, load_message
from tl_core.threads.visibility import ThreadRecord, can_read_record, readable_record
from tl_core.uow import UnitOfWork

KEY_ENABLED: Final = "channel.relay.enabled"
KEY_MAX_SEGMENTS: Final = "channel.relay.max_segments"
OFF: Final = "off"
UNAVAILABLE: Final = "unavailable"


class RelayRefused(Exception):
    """A relay that may not be made: ``code`` is ``off`` or ``unavailable`` (never the cause)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Source:
    """What is relayed: the record and the message, as the sender may read them."""

    record: ThreadRecord
    message: MessageRow


@dataclass(frozen=True)
class Candidate:
    """One recipient and the one binding the text goes to."""

    account: str
    binding_id: str


def enabled(conn: Connection, scope: str) -> bool:
    """``channel.relay.enabled`` as the project of ``scope`` sets it (off by default)."""
    project = scope.removeprefix("project:") if scope.startswith("project:") else None
    return value_of(conn, KEY_ENABLED, project=project) is True


def person_of(conn: Connection, actor: str) -> bool:
    """Whether ``actor`` is an active ``person`` account, named exactly (no agent, no sim)."""
    if not actor.startswith("user:"):
        return False
    try:
        account = find_account(conn, username=actor[len("user:") :])
    except Exception:  # an unusable name is no account
        return False
    return (
        account is not None
        and account.status == "active"
        and account.kind == "person"
        and actor == actor_for(account.kind, account.username)
    )


def internal_only(conn: Connection, record_id: str) -> bool:
    """Whether the record is of the ``internal`` class: the lowest viewer reads it."""
    return not is_hidden(conn, record_id, LOWEST)


def source_of(
    uow: UnitOfWork, *, actor: str, scope: str, record_id: str, message_id: str
) -> Source:
    """The message to relay, or a refusal.

    A record the sender may not read is ``RecordNotFoundError``, as everywhere else; a missing
    message is ``ThreadMessageNotFoundError``."""
    conn = uow.conn()
    record = readable_record(uow, record_id, actor=actor, scope=scope)
    if not enabled(conn, scope):
        raise RelayRefused(OFF)
    message = load_message(uow, record.id, message_id, scope)
    ok = (
        person_of(conn, actor)
        and message.author == actor
        and message.kind == "message"
        and message.via is None
        and message.binding_id is None
        and not message.retracted
        and not record.voided
        and threads_enabled(conn, record.scope, record.record_type)
        and record.key is not None
        and internal_only(conn, record.id)
    )
    if not ok:
        raise RelayRefused(UNAVAILABLE)
    return Source(record, message)


#: A relay opt-in counts only while no opt-out of the binding came after it: a STOP and a later
#: START do not give the relay back, a new ``RelayOptedIn`` does (README D33). The projector's flag
#: is not cleared by an opt-out (that is the S2b projector's), so the order of the events decides.
_LATEST = (
    "COALESCE((SELECT MAX(e.seq) FROM events e WHERE e.stream_id = b.id "
    "AND e.event_type = '{kind}'), 0)"
)
_AFTER_OPT_OUT = (
    f"b.relay_opt_in = :on AND {_LATEST.format(kind='Binding.RelayOptedIn')} > "
    f"{_LATEST.format(kind='Binding.OptedOut')}"
)
_RELAY_BINDINGS = text(
    "SELECT b.id, b.account FROM cur_channel_binding b WHERE b.state = 'active' "
    f"AND b.consent = 'opted_in' AND {_AFTER_OPT_OUT} ORDER BY b.account, b.id"
)
_RELAY_ONE = text(f"SELECT 1 FROM cur_channel_binding b WHERE b.id = :id AND {_AFTER_OPT_OUT}")


def usable(to: Bound | None, adapters: Mapping[str, ChannelAdapter]) -> bool:
    """A binding that may be sent to now: proved and active, opted in, with its address."""
    return (
        to is not None
        and to.state == "active"
        and to.consent == "opted_in"
        and to.address is not None
        and to.adapter in adapters
    )


def relay_opted_in(conn: Connection, binding_id: str) -> bool:
    """Whether the binding's relay opt-in stands now (set, and not followed by an opt-out)."""
    return conn.execute(_RELAY_ONE, {"id": binding_id, "on": True}).first() is not None


def candidates(
    uow: UnitOfWork, source: Source, sender: str, adapters: Mapping[str, ChannelAdapter]
) -> list[Candidate]:
    """The people the relay may go to now: one binding each, the preferred kind, not the sender."""
    conn = uow.conn()
    by_account: dict[str, list[Bound]] = {}
    for row in conn.execute(_RELAY_BINDINGS, {"on": True}):
        account = str(row.account)
        if account == sender:
            continue
        found = binding(conn, str(row.id))
        if usable(found, adapters):
            assert found is not None
            by_account.setdefault(account, []).append(found)
    chosen: list[Candidate] = []
    for account, bound in by_account.items():
        if not person_of(conn, account) or not can_read_record(uow, source.record.id, account):
            continue
        for kind in PREFERRED_ORDER:
            first = next((b for b in bound if b.kind == kind), None)
            if first is not None:
                chosen.append(Candidate(account, first.id))
                break
    return chosen
