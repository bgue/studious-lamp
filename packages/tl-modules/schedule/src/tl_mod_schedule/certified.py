"""The certified schedule read API: what a route, an MCP tool or the CLI returns (P2-SCH2).

Every function here only reads. Which certification is current or past, and which was in force
on a day, is decided by ``certified_rules``. The days of an activity use the days rule of
``views.float_trend`` (``DEFAULT_DAY_HOURS`` when the calendar is unknown). A missing,
other-project or unknown certification is one ``ScheduleNotFoundError`` with one text, so a
caller cannot tell them apart.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel
from sqlalchemy import Connection

from tl_mod_schedule import certified_rules, orphans, registry
from tl_mod_schedule.errors import ScheduleNotFoundError
from tl_mod_schedule.registry import (
    DEFAULT_DAY_HOURS,
    ActivityRow,
    CertificationRow,
    RelationshipRow,
    SnapshotRow,
)

MAX_ROWS = 5000
DEFAULT_ROWS = 1000
MAX_OFFSET = 10**9
NOT_FOUND = "no such certified schedule"


class CertifiedScheduleView(BaseModel):
    schedule: str
    number: int
    key: str
    kind: str
    status: Literal["current", "past"]
    superseded_by_number: int | None
    certified_by: str
    certified_at: str
    note: str | None
    snapshot_number: int
    data_date: str | None
    source_name: str | None
    source_sha256: str | None
    typed_sha256: str | None
    activity_count: int | None
    relationship_count: int | None
    p6_version: str | None
    p6_project: str | None
    activities_path: str
    relationships_path: str


class CertifiedList(BaseModel):
    total: int
    offset: int
    limit: int
    next_offset: int | None
    rows: list[CertifiedScheduleView]


class ActivityRowOut(BaseModel):
    activity_id: str
    name: str
    wbs_id: str
    wbs_path: str
    calendar_id: str
    calendar_name: str | None
    status: str
    target_start: str | None
    target_finish: str | None
    early_start: str | None
    early_finish: str | None
    actual_start: str | None
    actual_finish: str | None
    percent_complete: float
    remaining_duration_days: float | None
    total_float_days: float | None
    critical: bool


class RelationshipRowOut(BaseModel):
    pred_activity_id: str
    succ_activity_id: str
    relationship_type: str
    lag_hours: float


class ActivityTable(BaseModel):
    header: CertifiedScheduleView
    total: int
    offset: int
    limit: int
    next_offset: int | None
    rows: list[ActivityRowOut]


class RelationshipTable(BaseModel):
    header: CertifiedScheduleView
    total: int
    offset: int
    limit: int
    next_offset: int | None
    rows: list[RelationshipRowOut]


# --- checks --------------------------------------------------------------------------------------


def _check_page(limit: int, offset: int) -> None:
    if not 1 <= limit <= MAX_ROWS:
        raise ValueError(f"limit must be between 1 and {MAX_ROWS}")
    if not 0 <= offset <= MAX_OFFSET:
        raise ValueError(f"offset must be between 0 and {MAX_OFFSET}")


def _next(offset: int, count: int, total: int) -> int | None:
    return offset + count if offset + count < total else None


# --- finding things ------------------------------------------------------------------------------


def _locate(
    conn: Connection, scope: str, schedule: str, number: int
) -> tuple[CertificationRow, list[CertificationRow]]:
    """The certification ``number`` of the schedule ``schedule`` of the scope, and every
    certification of that schedule (the rules need them all)."""
    found = registry.find_schedule(conn, scope, schedule)
    if found is None:
        raise ScheduleNotFoundError(NOT_FOUND)
    rows = registry.certifications_of(conn, found.id)
    for row in rows:
        if row.number == number:
            return row, rows
    raise ScheduleNotFoundError(NOT_FOUND)


def _path(project: str, schedule: str, number: int, leaf: str) -> str:
    return f"/projects/{project}/certified-schedules/{schedule}/{number}/{leaf}"


def _header(
    row: CertificationRow,
    rows: list[CertificationRow],
    snapshot: SnapshotRow,
) -> CertifiedScheduleView:
    project = row.scope.partition(":")[2]
    return CertifiedScheduleView(
        schedule=row.schedule_code,
        number=row.number,
        key=row.key,
        kind=row.kind,
        status=certified_rules.status_of(row, rows),
        superseded_by_number=certified_rules.superseded_by(row, rows),
        certified_by=row.certified_by,
        certified_at=row.certified_at,
        note=row.note,
        snapshot_number=row.snapshot_number,
        data_date=row.data_date,
        source_name=snapshot.source_name,
        source_sha256=row.source_sha256,
        typed_sha256=row.typed_sha256,
        activity_count=snapshot.activity_count,
        relationship_count=snapshot.relationship_count,
        p6_version=snapshot.p6_version,
        p6_project=snapshot.p6_project,
        activities_path=_path(project, row.schedule_code, row.number, "activities"),
        relationships_path=_path(project, row.schedule_code, row.number, "relationships"),
    )


def _snapshot_of(conn: Connection, row: CertificationRow) -> SnapshotRow:
    snapshot = registry.get_snapshot(conn, row.snapshot_id)
    if snapshot is None:  # a certification names its snapshot; the foreign key keeps it there
        raise ScheduleNotFoundError(NOT_FOUND)
    return snapshot


# --- the list ------------------------------------------------------------------------------------


def certified_list(
    conn: Connection,
    scope: str,
    *,
    schedule: str | None = None,
    kind: str | None = None,
    status: Literal["current", "past", "all"] = "current",
    as_of: str | None = None,
    limit: int = DEFAULT_ROWS,
    offset: int = 0,
) -> CertifiedList:
    """The certifications of the scope, by schedule code, kind, then number descending.

    ``status`` picks current, past or all of them; ``as_of`` (a ``YYYY-MM-DD`` day) ignores
    ``status`` and gives what was in force on that day. ``total`` counts before the page.
    """
    _check_page(limit, offset)
    if status not in ("current", "past", "all"):
        raise ValueError("status must be current, past or all")
    # Validates the day (ValueError for a bad one) even when there is nothing to judge.
    if as_of is not None:
        certified_rules.in_force_on([], as_of)
    schedule_id: str | None = None
    if schedule is not None:
        found = registry.find_schedule(conn, scope, schedule)
        if found is None:
            raise ScheduleNotFoundError(NOT_FOUND)
        schedule_id = found.id

    groups: dict[str, list[CertificationRow]] = {}
    for row in registry.list_certifications(conn, scope):
        if schedule_id is None or row.schedule_id == schedule_id:
            groups.setdefault(row.schedule_id, []).append(row)

    selected: list[tuple[CertificationRow, list[CertificationRow]]] = []
    for group in groups.values():
        if as_of is not None:
            picked = certified_rules.in_force_on(group, as_of, kind=kind)
            selected.extend((row, group) for row in picked)
            continue
        for row in group:
            if kind is not None and row.kind != kind:
                continue
            if status != "all" and certified_rules.status_of(row, group) != status:
                continue
            selected.append((row, group))
    if as_of is not None:
        selected.sort(key=lambda pair: (pair[0].schedule_code, pair[0].kind))
    else:
        selected.sort(key=lambda pair: (pair[0].schedule_code, pair[0].kind, -pair[0].number))

    total = len(selected)
    page = selected[offset : offset + limit]
    snapshots: dict[str, SnapshotRow] = {}
    rows: list[CertifiedScheduleView] = []
    for row, group in page:
        if row.snapshot_id not in snapshots:
            snapshots[row.snapshot_id] = _snapshot_of(conn, row)
        rows.append(_header(row, group, snapshots[row.snapshot_id]))
    return CertifiedList(
        total=total,
        offset=offset,
        limit=limit,
        next_offset=_next(offset, len(rows), total),
        rows=rows,
    )


# --- one certification ---------------------------------------------------------------------------


def certified_header(
    conn: Connection, scope: str, schedule: str, number: int
) -> CertifiedScheduleView:
    row, rows = _locate(conn, scope, schedule, number)
    return _header(row, rows, _snapshot_of(conn, row))


def _table_source(
    conn: Connection, scope: str, schedule: str, number: int
) -> tuple[CertifiedScheduleView, SnapshotRow]:
    row, rows = _locate(conn, scope, schedule, number)
    snapshot = _snapshot_of(conn, row)
    orphans.require_rows(conn, snapshot)
    return _header(row, rows, snapshot), snapshot


def _days(hours: float | None, day_hr: float) -> float | None:
    return None if hours is None else round(hours / day_hr, 2)


def _activity_out(
    a: ActivityRow, day_hours: dict[str, float], names: dict[str, str]
) -> ActivityRowOut:
    # The days rule of views.float_trend: the calendar's hours per day, 8 when it is unknown.
    day_hr = day_hours.get(a.calendar_id) or DEFAULT_DAY_HOURS
    return ActivityRowOut(
        activity_id=a.activity_id,
        name=a.name,
        wbs_id=a.wbs_id,
        wbs_path=a.wbs_path,
        calendar_id=a.calendar_id,
        calendar_name=names.get(a.calendar_id),
        status=a.status,
        target_start=a.target_start,
        target_finish=a.target_finish,
        early_start=a.early_start,
        early_finish=a.early_finish,
        actual_start=a.actual_start,
        actual_finish=a.actual_finish,
        percent_complete=a.percent_complete,
        remaining_duration_days=_days(a.remaining_duration_hr, day_hr),
        total_float_days=_days(a.total_float_hr, day_hr),
        critical=a.critical,
    )


def certified_activities(
    conn: Connection,
    scope: str,
    schedule: str,
    number: int,
    *,
    limit: int = DEFAULT_ROWS,
    offset: int = 0,
) -> ActivityTable:
    _check_page(limit, offset)
    header, snapshot = _table_source(conn, scope, schedule, number)
    total, found = registry.activity_page(conn, snapshot.id, limit=limit, offset=offset)
    day_hours = registry.day_hours(conn, snapshot.id)
    names = registry.calendar_names(conn, snapshot.id)
    rows = [_activity_out(a, day_hours, names) for a in found]
    return ActivityTable(
        header=header,
        total=total,
        offset=offset,
        limit=limit,
        next_offset=_next(offset, len(rows), total),
        rows=rows,
    )


def _relationship_out(r: RelationshipRow) -> RelationshipRowOut:
    return RelationshipRowOut(
        pred_activity_id=r.pred_activity_id,
        succ_activity_id=r.succ_activity_id,
        relationship_type=r.relationship_type,
        lag_hours=r.lag_hr,
    )


def certified_relationships(
    conn: Connection,
    scope: str,
    schedule: str,
    number: int,
    *,
    limit: int = DEFAULT_ROWS,
    offset: int = 0,
) -> RelationshipTable:
    _check_page(limit, offset)
    header, snapshot = _table_source(conn, scope, schedule, number)
    everything = registry.relationships(conn, snapshot.id)
    total = len(everything)
    rows = [_relationship_out(r) for r in everything[offset : offset + limit]]
    return RelationshipTable(
        header=header,
        total=total,
        offset=offset,
        limit=limit,
        next_offset=_next(offset, len(rows), total),
        rows=rows,
    )


__all__ = [
    "MAX_ROWS",
    "DEFAULT_ROWS",
    "NOT_FOUND",
    "ActivityRowOut",
    "ActivityTable",
    "CertifiedList",
    "CertifiedScheduleView",
    "RelationshipRowOut",
    "RelationshipTable",
    "certified_activities",
    "certified_header",
    "certified_list",
    "certified_relationships",
]
