"""Read views of distributions (ADR-0080 decision 2): the list and one detail.

A distribution is project text a controller typed (a heading, entries naming roles, words and
accounts), at the lowest class and about no record, so the only filter is the viewer's own hidden
filter, applied inside the statement and before ``LIMIT`` and the count like every forms list. The
entries are shown as typed; the people they name are never listed here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import Connection, Row, text
from tl_core import confidentiality

from tl_mod_forms.names import DISTRIBUTION_VIEW
from tl_mod_forms.views import MAX_LIMIT, MIN_LIMIT, Page, json_list

_COLUMNS = (
    "v.id, v.key, v.form_code, v.version_policy, v.audience_json, v.cadence, v.due_time, "
    "v.surfaces_json, v.active_from, v.active_until, v.heading, v.issued_by, v.withdrawn_at"
)


@dataclass(frozen=True)
class DistributionRow:
    id: str
    key: str | None
    form_code: str
    version_policy: str
    audience: list[str]
    cadence: str
    due_time: str | None
    surfaces: list[str]
    active_from: str
    active_until: str | None
    heading: str
    issued_by: str | None
    state: str
    """``Active`` or ``Withdrawn``."""


def _strings(value: object) -> list[str]:
    return [item for item in json_list(value) if isinstance(item, str)]


def _row(row: Row[Any]) -> DistributionRow:
    return DistributionRow(
        id=str(row.id),
        key=None if row.key is None else str(row.key),
        form_code=str(row.form_code),
        version_policy=str(row.version_policy),
        audience=_strings(row.audience_json),
        cadence=str(row.cadence),
        due_time=None if row.due_time is None else str(row.due_time),
        surfaces=_strings(row.surfaces_json),
        active_from=str(row.active_from),
        active_until=None if row.active_until is None else str(row.active_until),
        heading=str(row.heading),
        issued_by=None if row.issued_by is None else str(row.issued_by),
        state="Withdrawn" if row.withdrawn_at is not None else "Active",
    )


def distribution_list(
    conn: Connection,
    scope: str,
    *,
    today: date,
    active: bool | None = None,
    limit: int = 100,
    offset: int = 0,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> Page[DistributionRow]:
    """The distributions of ``scope``, newest key first. ``active=True`` keeps those not withdrawn
    whose days include ``today``; ``False`` keeps the others. Hidden ones are left out of the rows
    and of ``total``."""
    visible, extra = confidentiality.not_hidden_each("v.id", viewer)
    conditions = ["v.scope = :scope", "v.voided = :no", visible]
    params: dict[str, Any] = {"scope": scope, "no": False, "day": today.isoformat(), **extra}
    live = (
        "(v.withdrawn_at IS NULL AND v.active_from <= :day "
        "AND (v.active_until IS NULL OR v.active_until >= :day))"
    )
    if active is True:
        conditions.append(live)
    elif active is False:
        conditions.append(f"NOT {live}")
    where = " AND ".join(conditions)
    rows = conn.execute(
        text(
            f"SELECT {_COLUMNS} FROM {DISTRIBUTION_VIEW} v WHERE {where} "
            "ORDER BY v.key DESC, v.id LIMIT :limit OFFSET :offset"
        ),
        {
            **params,
            "limit": min(max(int(limit), MIN_LIMIT), MAX_LIMIT),
            "offset": max(int(offset), 0),
        },
    )
    listed = [_row(row) for row in rows]
    total = conn.execute(
        text(f"SELECT count(*) FROM {DISTRIBUTION_VIEW} v WHERE {where}"), params
    ).scalar_one()
    return Page(rows=listed, total=int(total))


def distribution_detail(
    conn: Connection,
    scope: str,
    ref: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> DistributionRow | None:
    """The distribution of ``scope`` whose key or id is ``ref``; ``None`` when there is none or the
    viewer may not read it."""
    visible, extra = confidentiality.not_hidden_each("v.id", viewer)
    row = conn.execute(
        text(
            f"SELECT {_COLUMNS} FROM {DISTRIBUTION_VIEW} v "
            "WHERE v.scope = :scope AND v.voided = :no "
            f"AND (v.key = :ref OR v.id = :ref) AND {visible} "
            "ORDER BY CASE WHEN v.id = :ref THEN 0 ELSE 1 END LIMIT 1"
        ),
        {"scope": scope, "no": False, "ref": ref, **extra},
    ).first()
    return None if row is None else _row(row)
