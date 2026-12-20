"""StartBinding: a signed-in person starts proving an address of their own.

In order: the actor is a person (never an agent, a sim, a service, nobody), the scope is the
company, the adapter exists and speaks this kind of address, a phone is in an enabled country, the
address is hashed once, no other proof of the account is live (a second ask for the same address is
a resend), the caller's own binding of the address was not ended inside the cool-off (another
account's history is never read), the hourly caps hold, then the binding
(``Record.Created`` and ``Binding.Created``, hash only), the address in ``ch_address``, the proof
row, the send and its ``Channel.MessageSent`` event. A refusal raises before anything is written;
the address is in no event and no error text.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Connection, text
from tl_core.services.commands import CommandResult
from tl_core.services.records import create_module_record
from tl_core.uow import UnitOfWork
from tl_core.webhooks.base import iso_z

from tl_mod_channel.commands import StartBinding
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import (
    Row,
    append,
    event,
    instance_of,
    load_row,
    own_holder,
    parse_payload,
    refuse_rule,
    refuse_state,
    require_company,
    rows_of,
    services,
    setting,
)
from tl_mod_channel.handlers.hashing import Hasher
from tl_mod_channel.handlers.phones import country_of, normalise_phone
from tl_mod_channel.handlers.proof import (
    check_send_cap,
    deliver,
    new_code,
    proof_expiry,
    record_send,
)
from tl_mod_channel.names import BINDING, BINDING_CREATED, BINDING_ENDED, ENDED, PENDING

TITLE = "Channel binding"
_ENDED_AT = text(
    "SELECT payload, effective_at FROM events WHERE stream_id = :id AND event_type = :kind "
    "ORDER BY seq DESC LIMIT 1"
)
#: Why a binding ended that starts the cool-off of its address; a dead proof replaced is not one.
NO_COOLOFF = frozenset({"replaced"})


def _address_of(cmd: StartBinding) -> str:
    if cmd.address_kind == "phone_e164":
        found = normalise_phone(cmd.address)
        if found is None:
            raise refuse_rule(texts.MSG_ADDRESS)
        return found
    return cmd.address


def _check_country(conn: Connection, address: str) -> None:
    allowed = [str(c) for c in setting(conn, "channel.countries")]
    if country_of(address) not in allowed:
        raise refuse_rule(texts.MSG_COUNTRY)


def _cooling(conn: Connection, same: list[Row], now: datetime) -> bool:
    """Whether a binding of the address ended inside ``channel.rebind_cooloff_hours``.

    ``same`` is the caller's own rows only: a binding of someone else's must not change the answer,
    or the cool-off tells that a number was recently bound (an existence oracle).
    """
    window = timedelta(hours=int(setting(conn, "channel.rebind_cooloff_hours")))
    for row in same:
        if row.state != ENDED:
            continue
        found = conn.execute(_ENDED_AT, {"id": row.id, "kind": BINDING_ENDED}).first()
        if found is None or parse_payload(found.payload).get("reason") in NO_COOLOFF:
            continue
        when = found.effective_at
        ended = when if isinstance(when, datetime) else datetime.fromisoformat(str(when))
        if now - ended < window:
            return True
    return False


def _live_proof(conn: Connection, binding_id: str, now: datetime) -> bool:
    found = conn.execute(
        text("SELECT expires_at, attempts FROM ch_proof WHERE binding_id = :b"), {"b": binding_id}
    ).first()
    if found is None:
        return False
    max_attempts = int(setting(conn, "channel.proof.max_attempts"))
    return str(found.expires_at) > iso_z(now) and int(found.attempts) < max_attempts


def handle_start_binding(uow: UnitOfWork, cmd: StartBinding) -> CommandResult:
    conn = uow.conn()
    sv = services()
    now = sv.clock()
    require_company(cmd)
    own_holder(conn, cmd)
    adapter = sv.adapters().get(cmd.adapter_instance)
    if adapter is None or adapter.capabilities.address_kind != cmd.address_kind:
        raise refuse_rule(texts.MSG_ADAPTER)
    address = _address_of(cmd)
    if cmd.address_kind == "phone_e164":
        _check_country(conn, address)
    instance = instance_of(conn, adapter.name)
    hasher = Hasher(conn, sv.key_id, now)
    digest = hasher.address(cmd.address_kind, instance, address)  # once; never logged
    mine = rows_of(conn, account=cmd.actor)
    same = rows_of(conn, address_hash=digest)
    if any(r.account == cmd.actor and r.state in ("active", "notices_only") for r in same):
        raise refuse_state(texts.MSG_BOUND)
    pending = [r for r in mine if r.state == PENDING]
    resend = next((r for r in pending if r.address_hash == digest), None)
    others = [r for r in pending if r is not resend]
    if any(_live_proof(conn, r.id, now) for r in others):
        raise refuse_state(texts.MSG_LIVE)
    if _cooling(conn, [r for r in same if r.account == cmd.actor], now):  # own history only
        raise refuse_state(texts.MSG_COOLOFF)
    sent_hour = check_send_cap(
        conn,
        binding_id=None if resend is None else resend.id,
        account=cmd.actor,
        address_hash=digest,
        now=now,
    )
    events: list[Any] = []
    for dead in others:  # a proof that is dead (voided or expired) gives way to this one
        events += _end_dead(uow, cmd, dead, now)
    retention = int(setting(conn, "channel.retention_days"))
    if resend is None:
        made = create_module_record(uow, cmd, record_type=BINDING, title=TITLE, key=None)
        events += made.events
        binding_id = made.stream_id
        created = event(
            BINDING_CREATED,
            now,
            binding_id=binding_id,
            account=cmd.actor,
            adapter=adapter.name,
            adapter_instance=instance,
            address_kind=cmd.address_kind,
            address_hash=digest,
            hash_key_id=hasher.key_id,
        )
        events += append(uow, cmd, binding_id, [created]).events
        conn.execute(
            text(
                "INSERT INTO ch_address (binding_id, adapter_instance, address_kind, address, "
                "purge_after) VALUES (:b, :i, :k, :a, :p)"
            ),
            {
                "b": binding_id,
                "i": instance,
                "k": cmd.address_kind,
                "a": address,
                "p": iso_z(now + timedelta(days=retention)),
            },
        )
    else:
        binding_id = resend.id
        conn.execute(text("DELETE FROM ch_proof WHERE binding_id = :b"), {"b": binding_id})
    code = new_code(int(setting(conn, "channel.proof.code_digits")), sv.rng)
    conn.execute(
        text(
            "INSERT INTO ch_proof (binding_id, code_hash, attempts, sends_hour, expires_at) "
            "VALUES (:b, :h, 0, :s, :e)"
        ),
        {
            "b": binding_id,
            "h": hasher.code(binding_id, code),
            "s": sent_hour,
            "e": iso_z(proof_expiry(conn, now)),
        },
    )
    minutes = int(setting(conn, "channel.proof.ttl_minutes"))
    body = texts.BODY_PROOF.format(code=code, minutes=minutes)
    deliver(adapter, cmd.address_kind, address, body)
    row = load_row(conn, binding_id)
    assert row is not None
    events += record_send(uow, cmd, row, texts.TEMPLATE_PROOF, body, hasher, now)
    final = load_row(conn, binding_id)
    version = conn.execute(
        text("SELECT version FROM cur_core_record WHERE id = :i"), {"i": binding_id}
    ).scalar_one()
    return CommandResult(
        stream_id=binding_id,
        key=None if final is None else final.key,
        version=int(version),
        events=events,
    )


def _end_dead(uow: UnitOfWork, cmd: StartBinding, dead: Row, now: datetime) -> list[Any]:
    """End a pending binding whose proof is dead, so a new address may be proved."""
    conn = uow.conn()
    conn.execute(text("DELETE FROM ch_proof WHERE binding_id = :b"), {"b": dead.id})
    ended = event(BINDING_ENDED, now, binding_id=dead.id, reason="replaced")
    conn.execute(
        text("UPDATE ch_address SET purge_after = :p WHERE binding_id = :b"),
        {
            "p": iso_z(now + timedelta(days=int(setting(conn, "channel.retention_days")))),
            "b": dead.id,
        },
    )
    return list(append(uow, cmd, dead.id, [ended]).events)
