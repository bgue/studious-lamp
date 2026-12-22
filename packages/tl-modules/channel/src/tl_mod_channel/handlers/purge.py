"""The purge of addresses (ADR-0036 d3): a row of ``ch_address`` goes after its ``purge_after``.

A form fill (``ch_form_fill``) is kept while its binding is active and opted in, and for the idle
limit after its last answer; never past ``channel.retention_days``. A review link
(``ch_form_link``) goes when it is used or its ten minutes are over.

An address is kept while its binding is bound and for ``channel.retention_days`` after it ends or
after a proof that never finished. The ledger keeps nothing reversible: only the keyed hash.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Connection, text
from tl_core.channels.formfill import limits, link
from tl_core.channels.formfill import store as fill_store
from tl_core.channels.stopwork import store as halt_store
from tl_core.settings.resolver import value_of
from tl_core.webhooks.base import iso_z


def purge_due(conn: Connection, now: datetime) -> int:
    """Delete the addresses whose day has come; how many. The form fills go in the same run
    (P2-SITEFORMS-S6): idle ones, those of a binding that cannot be texted, and any older than
    ``channel.retention_days``; they are not counted. Nobody is told that their fill went, so the
    binding's focus is cleared with it (P2-SITEFORMS-S10): the next words, meant for the form, are
    not posted to a thread. An empty record id is newer than any notice before it."""
    keep = (limits.idle_minutes(conn), int(value_of(conn, "channel.retention_days")))
    halt_store.lapse(conn, now)  # an expired stop-work becomes its marker first
    for binding_id in fill_store.purgeable(conn, now, *keep):
        halt_store.clear_focus(conn, binding_id, now)
    fill_store.purge(conn, now, *keep)
    link.purge(conn, now)  # a used or timed-out review link (P2-SITEFORMS-S7b)
    done = conn.execute(
        text("DELETE FROM ch_address WHERE purge_after <= :now"), {"now": iso_z(now)}
    )
    return int(done.rowcount)
