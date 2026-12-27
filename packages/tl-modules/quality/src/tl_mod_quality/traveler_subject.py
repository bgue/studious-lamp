"""What a route traveler reads of an issue (ADR-0051 d1): its type picks the route
(``applies_to.subtype``) and the register fields are what a step's ``when`` may name."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, text
from tl_core.modules import TravelerSubject

from tl_mod_quality.names import ISSUE, ISSUE_TABLE

_FIELDS = ("issue_type", "severity", "category", "area", "system")
_SQL = text(f"SELECT {', '.join(_FIELDS)} FROM {ISSUE_TABLE} WHERE id = :id")


def _values(conn: Connection, issue_id: str) -> dict[str, Any]:
    row = conn.execute(_SQL, {"id": issue_id}).mappings().first()
    return {} if row is None else {k: v for k, v in row.items() if v is not None}


ISSUE_SUBJECT = TravelerSubject(
    record_type=ISSUE, values=_values, subtype_field="issue_type", reserved=_FIELDS
)
