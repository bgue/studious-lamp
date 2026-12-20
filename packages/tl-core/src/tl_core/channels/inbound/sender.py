"""Who sent a message: the binding whose address hash is the sender's (ADR-0036 d3; S2b F6).

The hash is the module's own: ``HMAC(HMAC(server key, LABEL), "<kind>:<instance>:<address>")``,
computed here with each live server key of the binding table in turn (key 1 when there is no
binding), so a row hashed under an older key id still matches. The address is hashed and dropped:
nothing here stores or logs it. A sender matches the binding of the adapter that is ``active`` or
``notices_only``, else an ``ended`` one (the only act of an ended binding is a ``START`` that is
told to link again); a ``pending`` binding has proved nothing and is no sender. Two ``active``
bindings of two accounts on one address match nobody: the message is never run as a guessed person.

``find_live`` is the other question, asked of an opt-out or a ``START``: every ``active`` or
``notices_only`` binding on the address, whatever the account or the key id. A number shared by two
accounts is one phone: a STOP from it silences all of them (stop wins, safety included).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from sqlalchemy import Connection, bindparam, text

from tl_core.channels.inbound.replay import instance_id
from tl_core.channels.notify.send import Bound, binding
from tl_core.channels.types import Address
from tl_core.integration.secrets import live_secrets

#: The label of the address hash: the same as ``tl_mod_channel.handlers.hashing.LABEL_ADDRESS``
#: (a test holds them equal).
LABEL_ADDRESS: Final = b"tl-channel-address-v1"
SECRET_KIND: Final = "action"
MAX_KEY_IDS: Final = 8
log = logging.getLogger(__name__)
_RANK: Final = {"active": 0, "notices_only": 1, "ended": 2}

_KEY_IDS = text("SELECT DISTINCT hash_key_id FROM cur_channel_binding ORDER BY hash_key_id")
_CANDIDATES = text(
    "SELECT id, account, state, opt_out_reason FROM cur_channel_binding WHERE adapter = :adapter "
    "AND address_hash IN :hashes ORDER BY id"
).bindparams(bindparam("hashes", expanding=True))


@dataclass(frozen=True)
class Sender:
    """The binding a message came from, and its account's actor text."""

    binding: Bound
    account: str
    #: Why the binding is opted out (``word``, ``press``, ``blocked``, ``web``), else ``None``.
    opt_out_reason: str | None = None


def address_hashes(conn: Connection, adapter: str, address: Address, now: datetime) -> list[str]:
    """The sender's address hash under each live key id of the binding table."""
    instance = instance_id(conn, adapter)
    message = f"{address.kind}:{instance}:{address.value}".encode()
    bound_ids = [int(r.hash_key_id) for r in conn.execute(_KEY_IDS)][:MAX_KEY_IDS]
    ids = bound_ids or [1]
    hashes: list[str] = []
    for key_id in ids:
        found = live_secrets(conn, SECRET_KIND, f"{key_id:026d}", now=now)
        if not found:
            continue
        derived = hmac.new(found[0].key(), LABEL_ADDRESS, hashlib.sha256).digest()
        hashes.append(hmac.new(derived, message, hashlib.sha256).hexdigest())
    if bound_ids and not hashes:  # a lost key: every inbound text, STOP included, is unknown
        log.warning("channel bindings exist but no live hash key is found; inbound is unmatched")
    return hashes


def find_live(
    conn: Connection,
    adapter: str,
    address: Address,
    now: datetime,
    hashes: list[str] | None = None,
) -> list[Sender]:
    """Every ``active`` or ``notices_only`` binding on the address (never ``ended``).

    ``hashes`` is the result of ``address_hashes`` when the caller has it already (one warning
    per text for a lost key)."""
    if hashes is None:
        hashes = address_hashes(conn, adapter, address, now)
    if not hashes:
        return []
    found: list[Sender] = []
    for r in conn.execute(_CANDIDATES, {"adapter": adapter, "hashes": hashes}):
        if str(r.state) not in ("active", "notices_only"):
            continue
        bound = binding(conn, str(r.id))
        if bound is not None:
            reason = None if r.opt_out_reason is None else str(r.opt_out_reason)
            found.append(Sender(bound, str(r.account), reason))
    return found


def find_sender(
    conn: Connection,
    adapter: str,
    address: Address,
    now: datetime,
    hashes: list[str] | None = None,
) -> Sender | None:
    """The sender's binding, or ``None`` (unbound, pending, or ambiguous)."""
    if hashes is None:
        hashes = address_hashes(conn, adapter, address, now)
    if not hashes:
        return None
    rows = [
        r
        for r in conn.execute(_CANDIDATES, {"adapter": adapter, "hashes": hashes})
        if str(r.state) in _RANK
    ]
    if not rows:
        return None
    best = min(_RANK[str(r.state)] for r in rows)
    top = [r for r in rows if _RANK[str(r.state)] == best]
    if best == 0 and len({str(r.account) for r in top}) > 1:
        return None
    chosen = top[-1] if best == 2 else top[0]
    found = binding(conn, str(chosen.id))
    return None if found is None else Sender(found, str(chosen.account))
