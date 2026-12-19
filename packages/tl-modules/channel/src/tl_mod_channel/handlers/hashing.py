"""Keyed hashes of the channel module: the address, a proof code, a message body.

One server key per key id lives in the secret store (``int_secret``, kind ``action``, owner id the
key id as 26 digits; ``tl_core.integration.secrets``): the schema has no owner kind of its own, so
the owner ids of this module are all zeros and the id, which no real definition ever has. Key 1 is
made on first use. Back the key up with the ledger (``docs/runbooks/channel-hash-key.md``). Each
purpose derives its own key from the server key with a label (``HMAC(server key, label)``), so a
hash of one purpose is never a hash of another: the address hash of
``<kind>:<instance>:<address>`` (ADR-0036 d3) cannot be used to guess a code or a body MAC.

A ``Hasher`` is made once per call; nothing here logs a key, an address or a code.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime

from sqlalchemy import Connection, text
from tl_core.integration.secrets import issue_secret, live_secrets
from tl_core.services.errors import InvalidStateError

from tl_mod_channel.handlers import texts
from tl_mod_channel.names import BINDING_TABLE

CURRENT_KEY_ID = 1
LABEL_ADDRESS = b"tl-channel-address-v1"
LABEL_CODE = b"tl-channel-code-v1"
LABEL_BODY = b"tl-channel-body-v1"


def _owner(key_id: int) -> str:
    return f"{key_id:026d}"


def _hashed_under(conn: Connection, key_id: int) -> bool:
    """Whether a binding already carries a hash made under ``key_id``."""
    found = conn.execute(
        text(f"SELECT 1 FROM {BINDING_TABLE} WHERE hash_key_id = :k LIMIT 1"), {"k": key_id}
    ).first()
    return found is not None


def _server_key(conn: Connection, key_id: int, now: datetime) -> bytes:
    """The live server key ``key_id``; key 1 is issued on first use of a clean ledger.

    A key is never issued when a binding already carries a hash under its id and the secret row is
    gone (a restore without the secret store): a new key would hash every address differently and
    silently orphan every opt-out. That is one fixed refusal; nothing is issued or written.

    The get-or-create is race-safe without a lock row of its own: it runs in a write unit of work,
    and both adapters serialise write transactions on the ledger (SQLite's write lock, Postgres's
    advisory lock), so two first uses cannot both find the key missing."""
    found = live_secrets(conn, "action", _owner(key_id), now=now)
    if not found and key_id == CURRENT_KEY_ID:
        if _hashed_under(conn, key_id):  # a restore lost the key: a new one would orphan the hashes
            raise InvalidStateError(texts.MSG_KEY_LOST)
        issue_secret(conn, "action", _owner(key_id), now=now)
        found = live_secrets(conn, "action", _owner(key_id), now=now)
    if not found:
        raise LookupError(f"no server key {key_id}")
    return found[0].key()


def _mac(key: bytes, label: bytes, message: str) -> str:
    derived = hmac.new(key, label, hashlib.sha256).digest()
    return hmac.new(derived, message.encode("utf-8"), hashlib.sha256).hexdigest()


class Hasher:
    """The keyed hashes under one server key (``key_id``)."""

    def __init__(self, conn: Connection, key_id: int, now: datetime) -> None:
        self.key_id = key_id
        self._key = _server_key(conn, key_id, now)

    def address(self, kind: str, instance: str, address: str) -> str:
        """HMAC-SHA256 hex of ``<kind>:<instance>:<address>``; the one hash an event may carry."""
        return _mac(self._key, LABEL_ADDRESS, f"{kind}:{instance}:{address}")

    def code(self, binding_id: str, code: str) -> str:
        """The stored form of a proof code; the code itself is never stored."""
        return _mac(self._key, LABEL_CODE, f"{binding_id}:{code}")

    def body(self, body: str) -> str:
        """The MAC an event holds in place of a message body."""
        return _mac(self._key, LABEL_BODY, body)
