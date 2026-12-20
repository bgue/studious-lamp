"""Dedupe of inbound messages (README D2; Sec-3): one ``int_replay`` row per provider message.

The row is ``<adapter>:<provider message id>`` (:func:`tl_core.channels.replay_id`) under the
endpoint id of the adapter instance (a row of ``ch_instance``, made on first use), written in the
unit of work of the delivery, so a delivery that rolls back leaves no row. It mirrors the shape of
``integration/inbound/gate.py`` (prune, then insert with ``ON CONFLICT DO NOTHING``) without calling
it: that gate is built for HTTP deliveries with an endpoint row, and is not edited. Rows older than
``channel.inbound_dedupe_hours`` are pruned on every call.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import Connection, text

from tl_core.util import new_ulid
from tl_core.webhooks.base import iso_z

_INSTANCE = text("SELECT instance_id FROM ch_instance WHERE adapter = :a")
_MAKE = text(
    "INSERT INTO ch_instance (adapter, instance_id) VALUES (:a, :i) ON CONFLICT DO NOTHING"
)
_PRUNE = text("DELETE FROM int_replay WHERE endpoint_id = :e AND seen_at < :cutoff")
_INSERT = text(
    "INSERT INTO int_replay (replay_id, endpoint_id, seen_at) VALUES (:id, :e, :t) "
    "ON CONFLICT DO NOTHING"
)


def instance_id(conn: Connection, adapter: str) -> str:
    """The id of the adapter instance: the replay endpoint id, and a part of the address hash."""
    found = conn.execute(_INSTANCE, {"a": adapter}).scalar_one_or_none()
    if found is not None:
        return str(found)
    conn.execute(_MAKE, {"a": adapter, "i": new_ulid()})
    return str(conn.execute(_INSTANCE, {"a": adapter}).scalar_one())


def first_seen(conn: Connection, adapter: str, replay: str, now: datetime, hours: int) -> bool:
    """Record ``replay``; true when it was not seen within ``hours`` (false: a duplicate)."""
    endpoint = instance_id(conn, adapter)
    conn.execute(_PRUNE, {"e": endpoint, "cutoff": iso_z(now - timedelta(hours=hours))})
    done = conn.execute(_INSERT, {"id": replay, "e": endpoint, "t": iso_z(now)})
    return done.rowcount == 1
