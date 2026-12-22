"""Read views of the scaffold register: the published functions and rows over the kit's reads
(``tl_core.kit.reads``; the columns, filters and lists are declared in ``kit.yaml``).

Every read takes keyword-only ``viewer=`` (default ``confidentiality.LOWEST``). Nothing here reads
the clock: the due questions take ``today`` (``YYYY-MM-DD``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from typing import Any, Final

from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.kit import reads

from tl_mod_scaffold._kit import KIT

MAX_LIMIT: Final = reads.MAX_LIMIT
EXPORT_FORMATS: Final = ("csv", "jsonl")
#: The exported columns, in order (the ``ScaffoldRow`` fields without ``id``).
EXPORT_COLUMNS: Final = (
    "key",
    "subject",
    "state",
    "tag",
    "tagged_on",
    "last_inspected_on",
    "next_due_on",
    "location",
    "elevation",
    "gridline",
    "load_class",
    "request_key",
)
MSG_STATE: Final = "unknown scaffold state"
MSG_TAG: Final = "unknown tag colour"
MSG_OVERDUE: Final = "overdue needs today (YYYY-MM-DD)"
MSG_FORMAT: Final = reads.MSG_FORMAT
_RECORD: Final = KIT.record("Scaffold")
#: The record with the exported columns only: the rows of the lists and the export.
_EXPORTED: Final = replace(
    _RECORD, columns=tuple(c for c in _RECORD.columns if c.name in EXPORT_COLUMNS)
)
_CHOICES: Final = {f.name: f.choices for f in _RECORD.filters}
#: A day for the reads that compare with none (``reads`` always takes one).
_NO_DAY: Final = "1970-01-01"


@dataclass(frozen=True)
class ScaffoldRow:
    id: str  # the record id, for commands; never printed or exported
    key: str
    subject: str
    state: str
    tag: str | None
    tagged_on: str | None
    last_inspected_on: str | None
    next_due_on: str | None
    location: str | None  # the row's location_text
    elevation: str | None
    gridline: str | None
    load_class: str | None
    request_key: str | None  # the key of the scaffold request it was registered from


@dataclass(frozen=True)
class InspectionRow:
    key: str
    inspected_on: str
    inspector: str
    result: str
    tag: str | None
    note: str | None


@dataclass(frozen=True)
class ScaffoldDetail:
    row: ScaffoldRow
    inspection_count: int
    modify_reason: str | None
    dismantle_reason: str | None
    for_key: str | None  # the key of the record the request serves (an IWP)
    version: int
    inspections: list[InspectionRow]  # oldest first (inspected_on, key)


@dataclass(frozen=True)
class ScaffoldPage:
    rows: list[ScaffoldRow]
    total: int  # visible rows matching the filters, before the limit


def _row(row: Mapping[str, Any]) -> ScaffoldRow:
    return ScaffoldRow(id=row["id"], **{name: row[name] for name in EXPORT_COLUMNS})


def scaffold_list(
    conn: Connection,
    scope: str,
    *,
    state: str | None = None,
    tag: str | None = None,
    overdue: bool = False,
    today: str | None = None,
    limit: int = 200,
    offset: int = 0,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> ScaffoldPage:
    """Visible scaffolds of ``scope`` by key, ``limit`` of them from ``offset`` (V3-P0)."""
    if state is not None and state not in _CHOICES["state"]:
        raise ValueError(MSG_STATE)
    if tag is not None and tag not in _CHOICES["tag"]:
        raise ValueError(MSG_TAG)
    if overdue and today is None:
        raise ValueError(MSG_OVERDUE)
    filters = {k: v for k, v in (("state", state), ("tag", tag)) if v is not None}
    if overdue:
        filters["overdue"] = "true"
    page = reads.list_register(
        conn,
        _EXPORTED,
        scope,
        today=today if overdue and today is not None else _NO_DAY,
        filters=filters,
        limit=limit,
        offset=offset,
        viewer=viewer,
    )
    return ScaffoldPage(rows=[_row(r) for r in page.rows], total=page.total)


def scaffold_detail(
    conn: Connection,
    scope: str,
    key: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> ScaffoldDetail | None:
    """One scaffold with its inspections; ``None`` when absent, in another project or hidden."""
    found = reads.read_register(conn, KIT, _RECORD, scope, key, viewer=viewer)
    if found is None:
        return None
    row = found.row
    return ScaffoldDetail(
        row=_row(row),
        inspection_count=row["inspection_count"] or 0,
        modify_reason=row["modify_reason"],
        dismantle_reason=row["dismantle_reason"],
        for_key=row["for_key"],
        version=row["version"],
        inspections=[
            InspectionRow(**{n: child[n] for n in InspectionRow.__dataclass_fields__})
            for child in found.children["inspections"]
        ],
    )


def due_list(
    conn: Connection,
    scope: str,
    today: str,
    *,
    limit: int = 200,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> list[ScaffoldRow]:
    """Standing scaffolds (Inspected, In Use, Modify) whose next inspection is due on or before
    ``today``, soonest due first, then by key."""
    page = reads.list_register(
        conn, _EXPORTED, scope, today=today, list_name="due", limit=limit, viewer=viewer
    )
    return [_row(r) for r in page.rows]


def export_rows(rows: Sequence[ScaffoldRow], fmt: str) -> str:
    """The rows as ``csv`` (a header line, ``\\n`` line ends) or ``jsonl``; else ``ValueError``."""
    page = reads.KitPage(rows=[asdict(row) for row in rows], total=len(rows))
    return reads.export_register(_EXPORTED, page, fmt)


__all__ = [
    "EXPORT_COLUMNS",
    "EXPORT_FORMATS",
    "MAX_LIMIT",
    "InspectionRow",
    "ScaffoldDetail",
    "ScaffoldPage",
    "ScaffoldRow",
    "due_list",
    "export_rows",
    "scaffold_detail",
    "scaffold_list",
]
