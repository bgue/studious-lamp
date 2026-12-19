"""ConfirmBinding: the code typed back on the signed-in page.

The proof is the account's one pending binding with a live code. Whatever goes wrong (no code, a
voided one, an expired one, a wrong one) the answer is the same and carries no event: the handler
returns normally, because a raise would roll back the count of wrong tries that the voiding needs.
Three wrong tries (``channel.proof.max_attempts``) void the code. The right code, compared in
constant time, activates the binding and records the consent (``Binding.OptedIn``, text version
``v1``); when another account already holds the address as an active binding, this one becomes
``notices_only`` instead (ADR-0036 d5). A person who proves a new address ends their older
binding of the same adapter in the same unit (a rebind; the old address is told if it had opted
in); the old address stays unbindable for ``channel.rebind_cooloff_hours``.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import Connection, text
from tl_core.services.commands import CommandResult
from tl_core.uow import UnitOfWork
from tl_core.webhooks.base import iso_z

from tl_mod_channel.commands import ConfirmBinding
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import (
    NEVER,
    Row,
    append,
    event,
    guard,
    own_holder,
    require_company,
    rows_of,
    services,
    set_purge,
    setting,
)
from tl_mod_channel.handlers.hashing import Hasher
from tl_mod_channel.handlers.proof import codes_match, tell_change
from tl_mod_channel.names import (
    ACTIVE,
    BINDING_ACTIVATED,
    BINDING_ENDED,
    BINDING_NOTICES_ONLY,
    BINDING_OPTED_IN,
    NOTICES_ONLY,
    PENDING,
)

_PROOF = text("SELECT code_hash, attempts, expires_at FROM ch_proof WHERE binding_id = :b")


def _refused(conn: Connection, row: Row | None) -> CommandResult:
    """The answer to a code that did not work: no event, the one text is the caller's."""
    version = 0
    if row is not None:
        version = int(
            conn.execute(
                text("SELECT version FROM cur_core_record WHERE id = :i"), {"i": row.id}
            ).scalar_one()
        )
    return CommandResult(
        stream_id="" if row is None else row.id,
        key=None if row is None else row.key,
        version=version,
        events=[],
    )


def _holder_elsewhere(conn: Connection, row: Row) -> bool:
    """Whether another account holds this address as an active (writing) binding."""
    return any(
        r.address_hash == row.address_hash and r.account != row.account and r.state == ACTIVE
        for r in rows_of(conn, address_hash=row.address_hash)
    )


def handle_confirm_binding(uow: UnitOfWork, cmd: ConfirmBinding) -> CommandResult:
    conn = uow.conn()
    sv = services()
    now = sv.clock()
    require_company(cmd)
    own_holder(conn, cmd)
    waiting = [
        (r, proof)
        for r in rows_of(conn, account=cmd.actor)
        if r.state == PENDING
        for proof in [conn.execute(_PROOF, {"b": r.id}).first()]
        if proof is not None
    ]
    if not waiting:
        return _refused(conn, None)
    row, proof = waiting[-1]  # one live code per account: the newest
    hasher = Hasher(conn, sv.key_id, now)
    attempts = int(proof.attempts)
    right = codes_match(str(proof.code_hash), hasher.code(row.id, cmd.code))
    live = str(proof.expires_at) > iso_z(now) and attempts < int(
        setting(conn, "channel.proof.max_attempts")
    )
    if not (right and live):
        attempts += 1
        if attempts >= int(setting(conn, "channel.proof.max_attempts")) or not live:
            conn.execute(text("DELETE FROM ch_proof WHERE binding_id = :b"), {"b": row.id})
        else:
            conn.execute(
                text("UPDATE ch_proof SET attempts = :a WHERE binding_id = :b"),
                {"a": attempts, "b": row.id},
            )
        return _refused(conn, row)
    # proved
    guard(row, BINDING_ACTIVATED)
    shared = _holder_elsewhere(conn, row)
    retention = iso_z(now + timedelta(days=int(setting(conn, "channel.retention_days"))))
    events: list[Any] = []
    for old in rows_of(conn, account=cmd.actor):  # a rebind: the older binding of this adapter ends
        if old.id != row.id and old.adapter == row.adapter and old.state in (ACTIVE, NOTICES_ONLY):
            guard(old, BINDING_ENDED)
            events += tell_change(uow, cmd, old)
            events += append(
                uow, cmd, old.id, [event(BINDING_ENDED, now, binding_id=old.id, reason="rebind")]
            ).events
            set_purge(conn, old.id, retention)
    conn.execute(text("DELETE FROM ch_proof WHERE binding_id = :b"), {"b": row.id})
    set_purge(conn, row.id, NEVER)
    move = BINDING_NOTICES_ONLY if shared else BINDING_ACTIVATED
    if shared:
        guard(row, BINDING_NOTICES_ONLY)
    result = append(
        uow,
        cmd,
        row.id,
        [
            event(move, now, binding_id=row.id),
            event(BINDING_OPTED_IN, now, binding_id=row.id, consent_version=texts.CONSENT_VERSION),
        ],
    )
    return CommandResult(
        stream_id=row.id, key=row.key, version=result.new_version, events=[*events, *result.events]
    )
