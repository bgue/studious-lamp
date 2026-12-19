"""The purge of addresses (ADR-0036 d3): a row of ``ch_address`` goes after its ``purge_after``.

An address is kept while its binding is bound and for ``channel.retention_days`` after it ends or
after a proof that never finished. The ledger keeps nothing reversible: only the keyed hash.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Connection, text
from tl_core.webhooks.base import iso_z


def purge_due(conn: Connection, now: datetime) -> int:
    """Delete the addresses whose day has come; how many."""
    done = conn.execute(
        text("DELETE FROM ch_address WHERE purge_after <= :now"), {"now": iso_z(now)}
    )
    return int(done.rowcount)
