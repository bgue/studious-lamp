"""The keyed code of a form's review: four digits typed, sixteen hex pressed (ADR-0037 d5).

Both come from HMAC-SHA-256 over (binding id, fill id, digest, nonce) under the server key of the
secret store, each under its own domain label, so a typed code never equals a press id. The digest
is the digest of the template pin, the command and its arguments (U4b2 builds it): change what
would be sent and the code changes. A new nonce per review means an old code confirms nothing.

The four digits are taken from the MAC two bytes at a time, a value below 60000 is kept
(``value % 10000``) and any other is thrown away, so every digit is uniform (no modulo bias); if a
whole MAC is thrown away, the next block (a counter in the input) is read. Leading zeros are kept.
The compare is constant time. Never log, print or put a code, key or nonce in an event, an error or
a ``repr``.
"""

from __future__ import annotations

import hashlib
import hmac
import itertools
from datetime import datetime
from typing import Final

from sqlalchemy import Connection

from tl_core.channels.notify.send import SECRET_KIND, Bound, binding
from tl_core.integration.secrets import live_secrets

LABEL_CODE: Final = b"tl-form-code-v1"
LABEL_PRESS: Final = b"tl-form-press-v1"
CODE_DIGITS: Final = 4
PRESS_HEX_CHARS: Final = 16
#: The largest multiple of 10,000 below 65,536: two bytes at or above it are thrown away.
_LIMIT: Final = 60000


def server_key(conn: Connection, binding: Bound, now: datetime) -> bytes | None:
    """The server key of the binding's hash key id, or ``None`` when it is not there (then no
    code can be made or checked: the caller refuses)."""
    found = live_secrets(conn, SECRET_KIND, f"{binding.hash_key_id:026d}", now=now)
    return found[0].key() if found else None


def server_key_of(conn: Connection, binding_id: str, now: datetime) -> bytes | None:
    """:func:`server_key` of the binding with this id (``None`` when it or the key is missing)."""
    found = binding(conn, binding_id)
    return None if found is None else server_key(conn, found, now)


def _mac(
    key: bytes, label: bytes, binding_id: str, fill_id: str, digest: str, nonce: str, block: int
) -> bytes:
    derived = hmac.new(key, label, hashlib.sha256).digest()
    parts = (binding_id, fill_id, digest, nonce)
    message = b"".join(len(p.encode()).to_bytes(4, "big") + p.encode() for p in parts)
    return hmac.new(derived, message + block.to_bytes(4, "big"), hashlib.sha256).digest()


def typed_code(key: bytes, binding_id: str, fill_id: str, digest: str, nonce: str) -> str:
    """The four digits a person types after ``YES``."""
    for block in itertools.count():
        mac = _mac(key, LABEL_CODE, binding_id, fill_id, digest, nonce, block)
        for i in range(0, len(mac), 2):
            value = int.from_bytes(mac[i : i + 2], "big")
            if value < _LIMIT:
                return f"{value % 10000:0{CODE_DIGITS}d}"
    raise AssertionError("unreachable")  # pragma: no cover


def press_id(key: bytes, binding_id: str, fill_id: str, digest: str, nonce: str) -> str:
    """The 64-bit id of the review's buttons: the same input under another label."""
    mac = _mac(key, LABEL_PRESS, binding_id, fill_id, digest, nonce, 0)
    return mac.hex()[:PRESS_HEX_CHARS]


def check(supplied: str, expected: str) -> bool:
    """Whether ``supplied`` is ``expected``, in constant time for any input: a wrong length, a
    non-digit or a long string is a wrong try, never an exception."""
    want = expected.encode()
    got = supplied.encode("utf-8", "replace")
    padded = (got + b"\x00" * len(want))[: len(want)]
    same = hmac.compare_digest(padded, want)
    return same & (len(got) == len(want))
