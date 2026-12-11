"""The signed token of the viewer-bytes route (ADR-0033, decision 4).

``v1.<base64url payload>.<base64url mac>``: the payload is canonical JSON of the file id, the
project, the account, the expiry and a random id; the mac is HMAC-SHA-256 over ``v1.<payload>``
under a key derived from the web secret with its own label. One file per token. This module reads
no environment: the caller hands over the secret (``derive_key``) and the clock (``issued_at``,
``now``, whole seconds). It logs nothing; the only thing a caller may log of a token is
``token_id``.

``verify_token`` answers the claims or ``None``: a bad shape, a bad mac, a wrong version, an
oversize token, a bad encoding and an expired token are one answer, with no text.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass
from typing import Any, cast

VERSION = "v1"
KEY_LABEL = b"tl-viewer-bytes-v1"
MIN_TTL_SECONDS = 60
MAX_TTL_SECONDS = 900
MAX_TOKEN_LENGTH = 1024
RANDOM_ID_BYTES = 16

_B64 = re.compile(r"[A-Za-z0-9_-]*")
_FIELDS = ("a", "e", "f", "p", "r", "v")


@dataclass(frozen=True)
class Claims:
    """What a valid token says."""

    file_id: str
    project: str
    account: str
    expires_at: int
    random_id: bytes


def derive_key(web_secret: bytes) -> bytes:
    """The signing key: HMAC-SHA-256 of the label under the web secret."""
    if not web_secret:
        raise ValueError("the web secret is empty")
    return hmac.new(web_secret, KEY_LABEL, hashlib.sha256).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes | None:
    """The bytes of a canonical unpadded base64url text, else ``None``."""
    if _B64.fullmatch(text) is None or len(text) % 4 == 1:
        return None
    try:
        data = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        return None
    return data if _b64(data) == text else None


def _mac(key: bytes, signed: str) -> bytes:
    return hmac.new(key, signed.encode("ascii"), hashlib.sha256).digest()


def issue_token(
    key: bytes,
    *,
    file_id: str,
    project: str,
    account: str,
    issued_at: int,
    ttl_seconds: int,
    random_id: bytes | None = None,
) -> str:
    """A token for one file, valid from ``issued_at`` for ``ttl_seconds`` (60 to 900)."""
    if not MIN_TTL_SECONDS <= ttl_seconds <= MAX_TTL_SECONDS:
        raise ValueError("ttl_seconds is out of bounds")
    if random_id is None:
        random_id = secrets.token_bytes(RANDOM_ID_BYTES)
    if len(random_id) != RANDOM_ID_BYTES:
        raise ValueError("a random id is 16 bytes")
    payload = {
        "a": account,
        "e": issued_at + ttl_seconds,
        "f": file_id,
        "p": project,
        "r": _b64(random_id),
        "v": 1,
    }
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    signed = f"{VERSION}.{_b64(body.encode('ascii'))}"
    return f"{signed}.{_b64(_mac(key, signed))}"


def _claims(payload: bytes, now: int) -> Claims | None:
    try:
        parsed: object = json.loads(payload.decode("ascii"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(parsed, dict):
        return None
    found = cast("dict[str, Any]", parsed)
    if tuple(sorted(found)) != _FIELDS:
        return None
    account, expires, file_id = found["a"], found["e"], found["f"]
    project, random_text, version = found["p"], found["r"], found["v"]
    if version != 1 or type(expires) is not int or not isinstance(random_text, str):
        return None
    if not all(isinstance(x, str) for x in (account, file_id, project)):
        return None
    random_id = _unb64(random_text)
    if random_id is None or len(random_id) != RANDOM_ID_BYTES or now >= expires:
        return None
    return Claims(
        file_id=file_id,
        project=project,
        account=account,
        expires_at=expires,
        random_id=random_id,
    )


def verify_token(key: bytes, token: str, *, now: int) -> Claims | None:
    """The claims of a token that is genuine and not yet expired at ``now``, else ``None``."""
    if not token.isascii() or len(token) > MAX_TOKEN_LENGTH:
        return None
    version, dot, rest = token.partition(".")
    body, dot2, tag = rest.partition(".")
    payload = _unb64(body)
    given = _unb64(tag)
    expected = _mac(key, f"{VERSION}.{body}")
    # compared even when the shape is wrong, so every failure costs the same
    same = hmac.compare_digest(expected, given if given is not None else b"")
    if version != VERSION or not dot or not dot2 or payload is None or not same:
        return None
    return _claims(payload, now)


def token_id(token: str) -> str:
    """The first 16 hex characters of the SHA-256 of a token: the only thing to log."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]
