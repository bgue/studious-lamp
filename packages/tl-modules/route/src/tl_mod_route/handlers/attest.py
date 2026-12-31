"""What a signature covers (ADR-0090 d6, amended by Q43).

A traveler subject may declare ``attest``. A signed step of such a traveler is confirmed or waived
only with the code the signer was shown. The code is always worked out here, as the reader with the
lowest clearance sees it, and only the value worked out here is stored. An ``attest`` that raises or
answers out of shape refuses the act. The unit holds the ledger's write lock from before its first
read, so nothing the code covers changes between the comparison and the commit.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.routes import StepDef

from tl_mod_route.errors import (
    MSG_ATTEST_CHANGED,
    MSG_ATTEST_FAILED,
    MSG_ATTEST_NEEDED,
    RouteStateError,
)
from tl_mod_route.readiness import TravelerRow
from tl_mod_route.subjects import subjects

#: The most bytes of the hash and counts an event keeps.
MAX_ATTEST: Final = 2048
_HASH: Final = re.compile(r"[0-9a-f]{64}")
#: A count is named by a word of the module, never by what was counted.
_NAME: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Attestation:
    """The sign code of a step and its counts."""

    hash: str
    counts: dict[str, int]


def declared(
    subject_type: str, step: StepDef
) -> Callable[[Connection, str, str], Mapping[str, Any]] | None:
    """The ``attest`` that covers this step: ``None`` when the step names no ``sign`` or the
    subject declares none."""
    if step.sign is None:
        return None
    return subjects()[subject_type].attest


def attestation(
    conn: Connection, subject_type: str, subject_id: str, step: StepDef
) -> Attestation | None:
    """The code of the step as it is now, or ``None`` when no code covers it. ``MSG_ATTEST_FAILED``
    when the subject cannot say. The read has a savepoint of its own: a statement that fails in it
    leaves the transaction usable (Postgres), so the page around it still reads."""
    attest = declared(subject_type, step)
    if attest is None:
        return None
    try:
        with confidentiality.use_viewer(confidentiality.LOWEST), conn.begin_nested():
            found = attest(conn, subject_id, step.key)
        code, counts = found["hash"], dict(found["counts"])
        usable = (
            isinstance(code, str)
            and _HASH.fullmatch(code) is not None
            and all(type(k) is str and _NAME.fullmatch(k) is not None for k in counts)
            and all(type(v) is int and v >= 0 for v in counts.values())
            and len(json.dumps({"hash": code, "counts": counts}).encode()) <= MAX_ATTEST
        )
    except Exception as exc:  # whatever it raised may name what it read: its class only
        _log.warning("attest failed: %s, step %s, %s", subject_type, step.key, type(exc).__name__)
        raise RouteStateError(MSG_ATTEST_FAILED) from None
    if not usable:
        raise RouteStateError(MSG_ATTEST_FAILED)
    return Attestation(code, counts)


def require_attest(
    conn: Connection, traveler: TravelerRow, step: StepDef, given: str | None
) -> dict[str, Any] | None:
    """What the event of a confirm or waiver keeps: ``None`` when no code covers the step. Else
    ``given`` must be the code worked out now, inside this unit of work. Only the hash is compared:
    the ``attest`` contract is that the hash covers the counts."""
    now = attestation(conn, traveler.subject_type, traveler.subject_id, step)
    if now is None:
        return None
    if given is None:
        raise RouteStateError(MSG_ATTEST_NEEDED)
    if given != now.hash:
        raise RouteStateError(MSG_ATTEST_CHANGED)
    return {"hash": now.hash, "counts": now.counts}
