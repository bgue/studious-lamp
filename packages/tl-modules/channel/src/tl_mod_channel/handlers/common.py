"""What the binding handlers share: injected services, rows, settings, appends, guards.

``Services`` holds what a test must be able to replace: the adapter lookup, the clock, the random
numbers of a code and the key id. ``use_services`` swaps them for a block. Nothing here reads the
wall clock or the random source except the defaults.

Refusals are core classes with the fixed texts of ``texts``: ``ForbiddenError`` (who), the
``InvalidAccountError`` rule refusal, ``InvalidStateError`` (a state or a cap) and
``RecordNotFoundError`` (a binding that is not the caller's answers as one that does not exist).
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import lru_cache
from typing import Any, Protocol

from sqlalchemy import Connection, text
from tl_core.auth.errors import ForbiddenError, InvalidAccountError
from tl_core.auth.module_roles import Holder, effective_roles, holder_for_actor
from tl_core.channels import ChannelAdapter, load_channels
from tl_core.ledger import AppendResult, NewEvent
from tl_core.services.commands import Command
from tl_core.services.errors import InvalidStateError, RecordNotFoundError
from tl_core.settings.resolver import value_of
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid, utcnow

from tl_mod_channel import MODULE
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.hashing import CURRENT_KEY_ID
from tl_mod_channel.names import (
    ACTIVE,
    BINDING,
    ENDED,
    FEED_NONE,
    INSTANCE_TABLE,
    NOTICES_ONLY,
    PENDING,
)

COMPANY = "company"
#: The ``purge_after`` of an address that is still bound: no day within the life of a ledger.
NEVER = "9999-12-31T23:59:59.000000Z"


@dataclass(frozen=True)
class Services:
    adapters: Callable[[], Mapping[str, ChannelAdapter]] = field(default=lambda: _installed())
    clock: Callable[[], datetime] = utcnow
    #: ``rng(n)``: a whole number from 0 to ``n - 1``.
    rng: Callable[[int], int] = secrets.randbelow
    key_id: int = CURRENT_KEY_ID


@lru_cache(maxsize=1)
def _installed() -> Mapping[str, ChannelAdapter]:
    return load_channels()


_services = Services()


def services() -> Services:
    return _services


@contextmanager
def use_services(**changes: Any) -> Iterator[Services]:
    """Replace some services for the block (a test injects the fakes, a clock, a counter)."""
    global _services
    before = _services
    _services = replace(before, **changes)
    try:
        yield _services
    finally:
        _services = before


# --- refusals ------------------------------------------------------------------------------------


def refuse_who() -> ForbiddenError:
    return ForbiddenError(texts.MSG_WHO)


def refuse_rule(message: str) -> InvalidAccountError:
    return InvalidAccountError(message)


def refuse_state(message: str = texts.MSG_STATE) -> InvalidStateError:
    return InvalidStateError(message)


def refuse_unknown() -> RecordNotFoundError:
    return RecordNotFoundError(texts.MSG_UNKNOWN)


# --- who -----------------------------------------------------------------------------------------


def require_company(cmd: Command) -> None:
    if cmd.scope != COMPANY:
        raise refuse_rule(texts.MSG_SCOPE)


def own_holder(conn: Connection, cmd: Command) -> Holder:
    """The holder of the actor, when it is a signed-in person (``user:`` of a ``person`` account).

    An ``agent`` account, a ``sim`` account, a service and an actor with no account are refused
    (D12, ADR-0036 d13): nothing but a person binds an address, and only their own.
    """
    holder = holder_for_actor(conn, cmd.actor)
    if (
        holder.kind != "person"
        or holder.account_id is None
        or holder.account_id.startswith("dev:")  # a dev-file ledger's stand-in: no account row
        or not cmd.actor.startswith("user:")
    ):
        raise refuse_who()
    return holder


def is_admin(conn: Connection, holder: Holder, scope: str = COMPANY) -> bool:
    return effective_roles(conn, holder, scope=scope, module=MODULE).source == "admin"


def holds_word(conn: Connection, holder: Holder, scope: str, word: str) -> bool:
    return word in effective_roles(conn, holder, scope=scope, module=MODULE).words


# --- settings ------------------------------------------------------------------------------------


def setting(conn: Connection, key: str) -> Any:
    return value_of(conn, key)


# --- rows ----------------------------------------------------------------------------------------

_ROW = (
    "SELECT b.id, r.key, b.account, b.adapter, b.adapter_instance, b.address_kind, "
    "b.address_hash, b.hash_key_id, b.state, b.consent, b.relay_opt_in "
    "FROM cur_channel_binding b JOIN cur_core_record r ON r.id = b.id"
)


@dataclass(frozen=True)
class Row:
    id: str
    key: str | None
    account: str
    adapter: str
    adapter_instance: str
    address_kind: str
    address_hash: str
    hash_key_id: int
    state: str
    consent: str
    relay_opt_in: bool

    @property
    def live(self) -> bool:
        return self.state != ENDED


def _row(found: Any) -> Row:
    return Row(
        id=str(found.id),
        key=None if found.key is None else str(found.key),
        account=str(found.account),
        adapter=str(found.adapter),
        adapter_instance=str(found.adapter_instance),
        address_kind=str(found.address_kind),
        address_hash=str(found.address_hash),
        hash_key_id=int(found.hash_key_id),
        state=str(found.state),
        consent=str(found.consent),
        relay_opt_in=bool(found.relay_opt_in),
    )


def load_row(conn: Connection, binding_id: str) -> Row | None:
    found = conn.execute(text(f"{_ROW} WHERE b.id = :id"), {"id": binding_id}).first()
    return None if found is None else _row(found)


def rows_of(
    conn: Connection, *, account: str | None = None, address_hash: str | None = None
) -> list[Row]:
    """Rows of one account or of one address hash (not both), oldest first."""
    if (account is None) == (address_hash is None):
        raise ValueError("give exactly one of account and address_hash")
    where, value = (
        ("b.account = :v", account)
        if account is not None
        else ("b.address_hash = :v", address_hash)
    )
    found = conn.execute(text(f"{_ROW} WHERE {where} ORDER BY b.id"), {"v": value}).all()
    return [_row(r) for r in found]


def instance_of(conn: Connection, adapter: str) -> str:
    """The id of an adapter instance (a row of ``ch_instance``, made on first use)."""
    found = conn.execute(
        text(f"SELECT instance_id FROM {INSTANCE_TABLE} WHERE adapter = :a"), {"a": adapter}
    ).scalar_one_or_none()
    if found is not None:
        return str(found)
    made = new_ulid()
    conn.execute(
        text(f"INSERT INTO {INSTANCE_TABLE} (adapter, instance_id) VALUES (:a, :i)"),
        {"a": adapter, "i": made},
    )
    return made


# --- the transition guards -----------------------------------------------------------------------

#: The states each event may follow. ``Binding.Created`` follows nothing (a new stream).
ALLOWED_FROM: dict[str, frozenset[str]] = {
    "Binding.Activated": frozenset({PENDING}),
    "Binding.NoticesOnly": frozenset({PENDING, ACTIVE}),
    "Binding.OptedIn": frozenset({ACTIVE, NOTICES_ONLY}),
    "Binding.OptedOut": frozenset({PENDING, ACTIVE, NOTICES_ONLY}),
    "Binding.Ended": frozenset({PENDING, ACTIVE, NOTICES_ONLY}),
}


def guard(row: Row, event_type: str) -> None:
    """Refuse (``InvalidStateError``, one text, nothing written) an event the state does not take:
    nothing follows ``Ended``, only a proved binding is activated once, and so on."""
    if row.state not in ALLOWED_FROM[event_type]:
        raise refuse_state()


# --- appends -------------------------------------------------------------------------------------


def silent(payload: dict[str, Any]) -> dict[str, Any]:
    return {**payload, "feed_policy": FEED_NONE}


def event(event_type: str, now: datetime, **payload: Any) -> NewEvent:
    """A channel event: the payload with its feed policy, effective at the injected clock's now."""
    return NewEvent(event_type=event_type, payload=silent(payload), effective_at=now)


class Acting(Protocol):
    """Who acts and from where: a command, or ``Acts`` for a caller that has none."""

    @property
    def actor(self) -> str: ...

    @property
    def source(self) -> str: ...

    @property
    def correlation_id(self) -> str | None: ...

    @property
    def causation_id(self) -> str | None: ...


@dataclass(frozen=True)
class Acts:
    actor: str
    source: str
    correlation_id: str | None = None
    causation_id: str | None = None


def append(uow: UnitOfWork, cmd: Acting, binding_id: str, events: list[NewEvent]) -> AppendResult:
    version = (
        uow.conn()
        .execute(text("SELECT version FROM cur_core_record WHERE id = :id"), {"id": binding_id})
        .scalar_one()
    )
    return uow.append(
        stream_id=binding_id,
        stream_type=BINDING,
        scope=COMPANY,
        expected_version=int(version),
        events=events,
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id or new_ulid(),
        causation_id=cmd.causation_id,
    )


def set_purge(conn: Connection, binding_id: str, when: str) -> None:
    conn.execute(
        text("UPDATE ch_address SET purge_after = :w WHERE binding_id = :b"),
        {"w": when, "b": binding_id},
    )


def parse_payload(value: Any) -> dict[str, Any]:
    parsed = json.loads(value) if isinstance(value, str | bytes) else value
    return dict(parsed)
