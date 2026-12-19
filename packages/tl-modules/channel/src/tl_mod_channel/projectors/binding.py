"""BindingProjector: ``Binding.*`` events move the binding row; ``Channel.*`` events only touch it.

``Record.Created`` makes the envelope row (``RecordProjector``); ``Binding.Created`` follows in the
same append and makes this module's row (state ``pending``, consent ``none``, no relay). Then:

* ``Activated`` sets state ``active``; ``NoticesOnly`` sets ``notices_only``; ``Ended`` sets
  ``ended``.
* ``OptedIn`` sets consent ``opted_in`` with the consent text version and clears the opt-out
  reason; ``OptedOut`` sets consent ``opted_out`` with its reason. Neither moves the state.
* ``RelayOptedIn`` and ``RelayOptedOut`` set the relay flag.
* ``Channel.MessageReceived``, ``MessageSent`` and ``DeliveryUpdated`` change no column: they move
  the envelope version and ``last_seq`` only, so the record version follows the stream.

The projector creates the operational tables as well, so they exist in one schema, and never writes
or clears them: a rebuild resets the binding rows only. The address is never in an event, so it is
never here.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, text
from tl_core.ledger import Event, iso_utc
from tl_schema.ddl_loader import statements

from tl_mod_channel.names import (
    ACTIVE,
    BINDING_ACTIVATED,
    BINDING_CREATED,
    BINDING_ENDED,
    BINDING_EVENTS,
    BINDING_NOTICES_ONLY,
    BINDING_OPTED_IN,
    BINDING_OPTED_OUT,
    BINDING_RELAY_OPTED_IN,
    BINDING_RELAY_OPTED_OUT,
    BINDING_TABLE,
    BINDING_VIEW,
    CONSENT_NONE,
    CONSENT_OPTED_IN,
    CONSENT_OPTED_OUT,
    ENDED,
    MESSAGE_EVENTS,
    NOTICES_ONLY,
    OPERATIONAL_TABLES,
    PENDING,
)

_TOUCH_SQL = text(
    "UPDATE cur_core_record SET version = :version, last_seq = :last_seq, updated_at = :stamp "
    "WHERE id = :id"
)
_INSERT = text(
    f"INSERT INTO {BINDING_TABLE} (id, scope, account, adapter, adapter_instance, address_kind, "
    "address_hash, hash_key_id, state, consent, relay_opt_in, last_seq) VALUES (:id, :scope, "
    ":account, :adapter, :adapter_instance, :address_kind, :address_hash, :hash_key_id, :state, "
    ":consent, :relay, :last_seq)"
)
_STATE = text(f"UPDATE {BINDING_TABLE} SET state = :state, last_seq = :last_seq WHERE id = :id")
_OPT_IN = text(
    f"UPDATE {BINDING_TABLE} SET consent = :consent, consent_version = :version, "
    "opt_out_reason = NULL, last_seq = :last_seq WHERE id = :id"
)
_OPT_OUT = text(
    f"UPDATE {BINDING_TABLE} SET consent = :consent, opt_out_reason = :reason, "
    "last_seq = :last_seq WHERE id = :id"
)
_RELAY = text(
    f"UPDATE {BINDING_TABLE} SET relay_opt_in = :relay, last_seq = :last_seq WHERE id = :id"
)
_BUMP = text(f"UPDATE {BINDING_TABLE} SET last_seq = :last_seq WHERE id = :id")

_STATE_OF = {BINDING_ACTIVATED: ACTIVE, BINDING_NOTICES_ONLY: NOTICES_ONLY, BINDING_ENDED: ENDED}
_RELAY_OF = {BINDING_RELAY_OPTED_IN: True, BINDING_RELAY_OPTED_OUT: False}


def ddl_for(table: str, dialect: str) -> list[str]:
    """The generated CREATE statements of ``table`` for ``dialect`` (``ValueError`` otherwise)."""
    if dialect == "sqlite" or dialect == "postgres":
        return statements(table, dialect)
    raise ValueError(f"unsupported dialect: {dialect}")


def touch_record(conn: Connection, event: Event) -> None:
    """Move the envelope row of the event's stream to the event's version."""
    params: dict[str, Any] = {
        "id": event.stream_id,
        "version": event.stream_version,
        "last_seq": event.seq,
        "stamp": iso_utc(event.recorded_at),
    }
    if conn.execute(_TOUCH_SQL, params).rowcount == 0:
        raise LookupError(f"no cur_core_record row for stream {event.stream_id}")


class BindingProjector:
    name = "channel_binding"
    handles = BINDING_EVENTS | MESSAGE_EVENTS

    def ddl(self, dialect: str) -> list[str]:
        statements_: list[str] = ddl_for(BINDING_TABLE, dialect) + ddl_for(BINDING_VIEW, dialect)
        for table in OPERATIONAL_TABLES:
            statements_ += ddl_for(table, dialect)
        return statements_

    def apply(self, conn: Connection, event: Event) -> None:
        payload: dict[str, Any] = event.payload
        kind = event.event_type
        key: dict[str, Any] = {"id": event.stream_id, "last_seq": event.seq}
        if kind == BINDING_CREATED:
            conn.execute(
                _INSERT,
                {
                    **key,
                    "scope": event.scope,
                    "account": payload["account"],
                    "adapter": payload["adapter"],
                    "adapter_instance": payload["adapter_instance"],
                    "address_kind": payload["address_kind"],
                    "address_hash": payload["address_hash"],
                    "hash_key_id": int(payload.get("hash_key_id") or 1),
                    "state": PENDING,
                    "consent": CONSENT_NONE,
                    "relay": False,
                },
            )
        else:
            done = self._move(conn, kind, key, payload)
            if done == 0:
                raise LookupError(f"no {BINDING_TABLE} row for stream {event.stream_id}")
        touch_record(conn, event)

    @staticmethod
    def _move(conn: Connection, kind: str, key: dict[str, Any], payload: dict[str, Any]) -> int:
        if kind in _STATE_OF:
            return conn.execute(_STATE, {**key, "state": _STATE_OF[kind]}).rowcount
        if kind == BINDING_OPTED_IN:
            version = payload["consent_version"]
            return conn.execute(
                _OPT_IN, {**key, "consent": CONSENT_OPTED_IN, "version": version}
            ).rowcount
        if kind == BINDING_OPTED_OUT:
            reason = payload["reason"]
            return conn.execute(
                _OPT_OUT, {**key, "consent": CONSENT_OPTED_OUT, "reason": reason}
            ).rowcount
        if kind in _RELAY_OF:
            return conn.execute(_RELAY, {**key, "relay": _RELAY_OF[kind]}).rowcount
        return conn.execute(_BUMP, key).rowcount  # a Channel.* event: no column changes

    def reset(self, conn: Connection) -> None:
        """Clears the binding rows only: the operational tables survive a rebuild."""
        conn.execute(text(f"DELETE FROM {BINDING_TABLE}"))
