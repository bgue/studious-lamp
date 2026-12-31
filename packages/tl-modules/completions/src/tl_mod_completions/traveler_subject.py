"""What a route traveler reads of a system (ADR-0051 d1): its kind picks the route
(``applies_to.subtype``). The route module reads the record as the actor first.

``blockers`` is given no viewer and needs none: every read of ``holds`` is the lowest viewer's,
whoever acts, and a record that filter drops holds the signature. So the answer never depends on
what the signer may see, and it names step keys only.

A signature keeps what it covered (``attest.py``). The steps are confirmed and waived in order, and
a signed step comes after every step before it in the route, so work recorded before a withdrawal
signs nothing after it, by a confirm or a waiver (ADR-0090 d5)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core.modules import TravelerSubject

from tl_mod_completions.attest import attest
from tl_mod_completions.holds import blockers
from tl_mod_completions.names import SYSTEM, SYSTEM_TABLE

_SQL = text(f"SELECT kind FROM {SYSTEM_TABLE} WHERE id = :id")


def _values(conn: Connection, subject_id: str) -> Mapping[str, Any]:
    return {"kind": conn.execute(_SQL, {"id": subject_id}).scalar_one()}


SYSTEM_SUBJECT: Final = TravelerSubject(
    record_type=SYSTEM,
    values=_values,
    subtype_field="kind",
    reserved=("kind",),
    blockers=blockers,
    ordered=True,
    attest=attest,
)
