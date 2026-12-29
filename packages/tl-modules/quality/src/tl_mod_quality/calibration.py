"""Whether an instrument may be used for a reading of a day, and which inspections a failed one
touches (ADR-0050 decisions 6 to 8).

Both are read from the calibration history, not from the instrument's current row, so a back-dated
reading is judged on its own day. Entries a later one corrects are left out. Nothing here writes.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

from sqlalchemy import Connection, Row, text
from tl_core import confidentiality
from tl_core.kit.reads import KitSection

from tl_mod_quality.errors import InspectionRuleError
from tl_mod_quality.names import (
    CALIBRATION,
    CALIBRATION_TABLE,
    FAILURE,
    INSPECTION_TABLE,
    INSTRUMENT,
    INSTRUMENT_TABLE,
    PLANNED,
    USE_TABLE,
)

MAX_LIMIT: Final = 500
SECTION_ROWS: Final = 50

RETIRED_WHY: Final = "retired"
FAILED_WHY: Final = "failed"
OVERDUE_WHY: Final = "overdue"
#: How each standing is said.
SAID: Final = {
    RETIRED_WHY: "retired",
    FAILED_WHY: "calibration failed",
    OVERDUE_WHY: "calibration overdue",
}

_ENTRIES_SQL = text(
    f"SELECT entry, on_date, due_on, seq FROM {CALIBRATION_TABLE} "
    "WHERE instrument_id = :id AND replaced = :no"
)
_ID_SQL = (
    "SELECT r.id FROM cur_core_record r WHERE r.scope = :scope AND r.type = :type "
    "AND r.key = :key AND r.voided = :no AND "
)
_RETIRED_SQL = text(f"SELECT retired_on FROM {INSTRUMENT_TABLE} WHERE id = :id")


def standing(entries: Iterable[Any], retired_on: str | None, day: date) -> str | None:
    """``None`` when the instrument may be used on ``day``, else why not. ``entries``: the rows of
    its history that are not replaced. The due day itself is good."""
    on = day.isoformat()
    if retired_on is not None and retired_on <= on:
        return RETIRED_WHY
    past = sorted((e for e in entries if e.on_date <= on), key=lambda e: e.seq)
    calibrations = [e for e in past if e.entry == CALIBRATION]
    failures = [e for e in past if e.entry == FAILURE]
    if failures and not any(c.seq > failures[-1].seq for c in calibrations):
        return FAILED_WHY
    if not calibrations or on > calibrations[-1].due_on:
        return OVERDUE_WHY
    return None


def entries_of(conn: Connection, instrument_id: str) -> list[Row[Any]]:
    """The history of an instrument without the replaced entries. The caller has read it."""
    return list(conn.execute(_ENTRIES_SQL, {"id": instrument_id, "no": False}))


def standing_of(conn: Connection, instrument_id: str, day: date) -> str | None:
    """:func:`standing` of the instrument, which the caller has read as the viewer."""
    retired = conn.execute(_RETIRED_SQL, {"id": instrument_id}).scalar_one()
    return standing(entries_of(conn, instrument_id), retired, day)


@dataclass(frozen=True)
class ImpactRow:
    """An inspection that took a reading with the instrument inside the window."""

    key: str
    title: str
    reading_on: str
    result: str | None
    state: str
    subject_key: str | None
    warning: str | None  # why the instrument could not be used that day, in words


def find_instrument(
    conn: Connection, scope: str, key: str, *, viewer: confidentiality.Viewer
) -> str | None:
    """The id of the instrument ``key``; ``None`` when absent, in another project or hidden."""
    visible, extra = confidentiality.not_hidden("r.id", viewer)
    params = {**extra, "scope": scope, "type": INSTRUMENT, "key": key, "no": False}
    found = conn.execute(text(_ID_SQL + visible), params).scalar_one_or_none()
    return None if found is None else str(found)


def failure_days(entries: Iterable[Any]) -> list[str]:
    """Every day of a failure, newest first."""
    return sorted({e.on_date for e in entries if e.entry == FAILURE}, reverse=True)


def window(entries: Iterable[Any], failed_on: str | None = None) -> tuple[str | None, str | None]:
    """``(since, until)``, the days of the readings to review, both ends included; ``None`` is
    open. After the failures of ``failed_on`` (the newest failure day when not given): from the
    calibration before the first of them to the calibration after the last. Never failed: from the
    newest calibration on."""
    ordered = sorted(entries, key=lambda e: e.seq)
    on = failed_on or next(iter(failure_days(ordered)), None)
    failed = [e.seq for e in ordered if e.entry == FAILURE and e.on_date == on]
    calibrations = [e for e in ordered if e.entry == CALIBRATION]
    if not failed:
        return calibrations[-1].on_date if calibrations else None, None
    before = [e.on_date for e in calibrations if e.seq < failed[0]]
    after = [e.on_date for e in calibrations if e.seq > failed[-1]]
    return before[-1] if before else None, after[0] if after else None


def impact(
    conn: Connection,
    scope: str,
    instrument_id: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
    limit: int = 50,
    offset: int = 0,
    failed_on: str | None = None,
) -> tuple[str | None, str | None, int, list[ImpactRow], list[str]]:
    """``(since, until, total, rows, failures)``: the inspections the viewer may read that took a
    reading with the instrument inside :func:`window` of ``failed_on``, by day then key. ``total``
    counts only those; ``failures`` is :func:`failure_days`. A ``failed_on`` that is none of them
    is refused. The caller has read the instrument as the viewer."""
    history = entries_of(conn, instrument_id)
    failures = failure_days(history)
    if failed_on is not None and failed_on not in failures:
        raise InspectionRuleError(f"no calibration failure on {failed_on}")
    since, until = window(history, failed_on)
    visible, extra = confidentiality.not_hidden_each("r.id", viewer)
    conds = ["u.instrument_id = :id", "u.scope = :scope", "r.voided = :no", visible]
    params: dict[str, Any] = {**extra, "id": instrument_id, "scope": scope, "no": False}
    if since is not None:
        conds.append("u.reading_on >= :since")
        params["since"] = since
    if until is not None:
        conds.append("u.reading_on <= :until")
        params["until"] = until
    source = (
        f"FROM {USE_TABLE} u JOIN cur_core_record r ON r.id = u.inspection_id "
        f"JOIN {INSPECTION_TABLE} i ON i.id = u.inspection_id "
        "LEFT JOIN cur_workflow_state ws ON ws.record_id = i.id "
        "LEFT JOIN cur_core_record s ON s.id = i.subject_id "
        f"WHERE {' AND '.join(conds)}"
    )
    total = conn.execute(text(f"SELECT COUNT(*) {source}"), params).scalar_one()
    params.update({"planned": PLANNED, "limit": max(1, min(limit, MAX_LIMIT))})
    params["offset"] = max(0, offset)
    found = conn.execute(
        text(
            "SELECT r.key AS key, r.title AS title, u.reading_on AS reading_on, "
            "i.result AS result, COALESCE(ws.state, :planned) AS state, s.key AS subject_key, "
            f"u.warning AS warning {source} ORDER BY u.reading_on, r.key "
            "LIMIT :limit OFFSET :offset"
        ),
        params,
    ).mappings()
    rows = [
        ImpactRow(**{**dict(f), "warning": None if f["warning"] is None else SAID[f["warning"]]})
        for f in found
    ]
    return since, until, int(total), rows, failures


def window_words(since: str | None, until: str | None) -> str:
    start = "the start" if since is None else since
    return f"Readings from {start} to {'now' if until is None else until}"


def earlier_words(failures: list[str], key: str) -> str | None:
    """How the windows of the failures before the newest are asked for; ``None`` when there is no
    such failure."""
    if len(failures) < 2:
        return None
    days = ", ".join(failures[1:])
    return f"Earlier failures: {days}, with: tl insp impact {key} --failed-on <day>"


def instrument_sections(conn: Connection, scope: str, row: Mapping[str, Any]) -> list[KitSection]:
    """The record page's table of affected inspections (``ModuleSpec.detail_sections``), as the
    viewer of the read; none when there is no row and no earlier failure to ask for."""
    viewer = confidentiality.current_viewer()
    since, until, total, rows, failures = impact(conn, scope, str(row["id"]), viewer=viewer)
    earlier = earlier_words(failures, str(row["key"]))
    if not rows and earlier is None:
        return []
    note = (
        f"{window_words(since, until)}. {len(rows)} of {total}, "
        f"more with: tl insp impact {row['key']}"
    )
    if earlier is not None:
        note = f"{note}. {earlier}"
    title = "Readings to review" if failures else "Readings since calibration"
    cells = tuple((r.key, r.title, r.reading_on, r.result or "", r.warning or "") for r in rows)
    columns = ("Number", "Title", "Reading", "Result", "Warning")
    return [KitSection("impact", title, note, columns, cells)]
