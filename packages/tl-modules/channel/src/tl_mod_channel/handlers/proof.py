"""The proof of an address: the code, the send caps, the send itself, the told change.

The code is ``channel.proof.code_digits`` digits from the injected random source, stored only as a
keyed hash (``ch_proof``). It is compared in constant time (``hmac.compare_digest``). A send is a
``Channel.MessageSent`` event on the binding's stream (template ``binding.proof``, the body only
as a MAC); the sends of the last hour are counted from those events by binding, by account and by
``address_hash``, so a second account or a second binding of one address cannot get round the cap.
"""

from __future__ import annotations

import hmac
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Connection, text
from tl_core.channels import Address, ChannelAdapter, ChannelError, OutboundMessage
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import (
    Acting,
    Row,
    append,
    event,
    parse_payload,
    refuse_rule,
    refuse_state,
    services,
    setting,
)
from tl_mod_channel.handlers.hashing import Hasher
from tl_mod_channel.names import ACTIVE, MESSAGE_SENT, NOTICES_ONLY

#: How many proof sends of one account or address are read to count the last hour; the other
#: messages (a told change, any later inbound or notice) are filtered out before this limit.
_WINDOW_ROWS = 200
_SENDS_SQL = text(
    "SELECT e.payload, e.effective_at, b.id AS binding_id, b.account, b.address_hash "
    "FROM events e JOIN cur_channel_binding b ON b.id = e.stream_id "
    "WHERE e.event_type = :kind AND e.payload LIKE :template "
    "AND (b.address_hash = :hash OR b.account = :account) "
    "ORDER BY e.seq DESC LIMIT :limit"
)
KIND_OF = {"phone_e164": "sms", "chat_user_id": "chat_direct"}


def new_code(digits: int, rng: Any) -> str:
    return f"{rng(10**digits):0{digits}d}"


def codes_match(stored: str, given: str) -> bool:
    """Constant-time comparison of two keyed hashes."""
    return hmac.compare_digest(stored.encode("ascii"), given.encode("ascii"))


def _as_time(value: Any) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def sends_in_hour(
    conn: Connection, *, binding_id: str | None, account: str, address_hash: str, now: datetime
) -> tuple[int, int, int]:
    """Proof codes sent in the last hour: by this binding, by this account, to this address hash."""
    since = now - timedelta(hours=1)
    by_binding = by_account = by_hash = 0
    rows = conn.execute(
        _SENDS_SQL,
        {
            "kind": MESSAGE_SENT,
            "template": f"%{texts.TEMPLATE_PROOF}%",  # a pre-filter; the exact test is below
            "hash": address_hash,
            "account": account,
            "limit": _WINDOW_ROWS,
        },
    )
    for row in rows:
        if parse_payload(row.payload).get("template_id") != texts.TEMPLATE_PROOF:
            continue
        if _as_time(row.effective_at) <= since:
            continue
        by_binding += 1 if binding_id is not None and str(row.binding_id) == binding_id else 0
        by_account += 1 if str(row.account) == account else 0
        by_hash += 1 if str(row.address_hash) == address_hash else 0
    return by_binding, by_account, by_hash


def check_send_cap(
    conn: Connection, *, binding_id: str | None, account: str, address_hash: str, now: datetime
) -> int:
    """Refuse a send that would pass ``channel.proof.sends_per_hour`` for the binding, the account
    or the address; the count of the address after this send otherwise."""
    cap = int(setting(conn, "channel.proof.sends_per_hour"))
    counts = sends_in_hour(
        conn, binding_id=binding_id, account=account, address_hash=address_hash, now=now
    )
    if any(count >= cap for count in counts):
        raise refuse_state(texts.MSG_CAP)
    return counts[2] + 1


def deliver(adapter: ChannelAdapter, kind: str, address: str, body: str) -> None:
    """Hand ``body`` to the adapter; any failure of the send is one fixed refusal."""
    try:
        adapter.send(OutboundMessage(to=Address(kind=kind, value=address), body=body))  # type: ignore[arg-type]
    except ChannelError:
        raise refuse_rule(texts.MSG_SEND) from None


def record_send(
    uow: UnitOfWork,
    cmd: Acting,
    row: Row,
    template: str,
    body: str,
    hasher: Hasher,
    now: datetime,
) -> Any:
    """Append ``Channel.MessageSent`` for a message just handed to the adapter."""
    sent = event(
        MESSAGE_SENT,
        now,
        message_id=new_ulid(),
        binding_id=row.id,
        adapter=row.adapter,
        direction="outbound",
        template_id=template,
        channel_kind=KIND_OF[row.address_kind],
        relay=False,
        body_mac=hasher.body(body),
        status="sent",  # every caller comes here only after the adapter accepted the message
    )
    return append(uow, cmd, row.id, [sent]).events


def proof_expiry(conn: Connection, now: datetime) -> datetime:
    return now + timedelta(minutes=int(setting(conn, "channel.proof.ttl_minutes")))


def tell_change(uow: UnitOfWork, cmd: Acting, row: Row) -> list[Any]:
    """Tell the address of ``row`` that its binding changed, when the person opted in to notices.

    Best effort: no adapter, no address, an opt-out or a failed send tells nothing and fails
    nothing. The change is the ledger's; the text is a fixed line.
    """
    conn = uow.conn()
    if row.consent != "opted_in" or row.state not in (ACTIVE, NOTICES_ONLY):
        return []
    adapter = services().adapters().get(row.adapter)
    found = conn.execute(
        text("SELECT address FROM ch_address WHERE binding_id = :b"), {"b": row.id}
    ).scalar_one_or_none()
    if adapter is None or found is None:
        return []
    try:
        adapter.send(
            OutboundMessage(
                to=Address(kind=row.address_kind, value=str(found)),  # type: ignore[arg-type]
                body=texts.BODY_CHANGED,
            )
        )
    except ChannelError:
        return []
    now = services().clock()
    hasher = Hasher(conn, row.hash_key_id, now)
    return record_send(uow, cmd, row, texts.TEMPLATE_CHANGED, texts.BODY_CHANGED, hasher, now)
