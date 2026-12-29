"""What a route traveler reads of an issue (ADR-0051 d1): its type picks the route
(``applies_to.subtype``) and the register fields are what a step's ``when`` may name.

Its steps are confirmed and waived in order (``ordered``).

Its ``close`` step waits while a ``car`` or ``ncr`` raised against it is Open. The blocker takes no
viewer: ``RaiseIssue`` is the only writer of ``about_id``, and it gives such an issue the root of
the one it is raised against (``handlers.issue.root_of``), so it is never classed above it."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any

from sqlalchemy import Connection, bindparam, text
from tl_core.modules import TravelerSubject

from tl_mod_quality.names import ISSUE, ISSUE_TABLE

_FIELDS = ("issue_type", "severity", "category", "area", "system")
_SQL = text(f"SELECT {', '.join(_FIELDS)} FROM {ISSUE_TABLE} WHERE id = :id")


def _values(conn: Connection, issue_id: str) -> dict[str, Any]:
    row = conn.execute(_SQL, {"id": issue_id}).mappings().first()
    return {} if row is None else {k: v for k, v in row.items() if v is not None}


_OPEN_CHILDREN = text(
    f"SELECT about_id FROM {ISSUE_TABLE} WHERE about_id IN :ids "
    "AND issue_type IN ('car', 'ncr') AND issue_status = 'Open'"
).bindparams(bindparam("ids", expanding=True))


def _blockers(conn: Connection, issue_ids: Sequence[str]) -> Mapping[str, Collection[str]]:
    """``close`` for each issue with an open corrective action; its own row is not read."""
    found = conn.execute(_OPEN_CHILDREN, {"ids": list(issue_ids)})
    return {str(row.about_id): {"close"} for row in found}


ISSUE_SUBJECT = TravelerSubject(
    record_type=ISSUE,
    values=_values,
    subtype_field="issue_type",
    reserved=_FIELDS,
    blockers=_blockers,
    ordered=True,
)
