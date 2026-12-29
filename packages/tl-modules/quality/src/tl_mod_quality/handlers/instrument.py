"""The rules of the instrument register (ADR-0050 decisions 6 to 8): hooks of ``kit.yaml``'s
``Instrument`` commands and the projection of the two calibration events.

A certificate is a PDF or image attached to the instrument that no calibration in force uses. It is
never taken unseen: the caller passes the id of one they were shown or named, and the offers carry a
default.
"""

from __future__ import annotations

from datetime import date, timedelta
from string import ascii_lowercase, ascii_uppercase
from typing import Any

from sqlalchemy import Connection, Row, text
from tl_core import sitetime
from tl_core.kit.common import require_row
from tl_core.kit.hooks import CommandHooks, Ctx, Step
from tl_core.ledger import Event, iso_utc

from tl_mod_quality._kit import RaiseIssue
from tl_mod_quality.errors import PunchRuleError
from tl_mod_quality.handlers.issue_shown import plain, quoted
from tl_mod_quality.names import (
    ACTIVE,
    CALIBRATION,
    CALIBRATION_TABLE,
    FAILURE,
    INSTRUMENT_CALIBRATED,
    INSTRUMENT_FAILED,
    INSTRUMENT_TABLE,
    RETIRED,
)

MSG_INTERVAL = "the interval must be 1 to 3660 days"
MSG_SERIAL = "another instrument of this project that is not retired has that serial number"
MSG_DATE = "that is not a date of the calendar, as YYYY-MM-DD"
MSG_FUTURE_DATE = "the date is in the future"
MSG_OLDER = "the date is before the last entry of this instrument"
MSG_DUE = "the due date is after the calibration date and at most the interval after it"
MSG_NO_CORRECTION = "only the last calibration of an active instrument can be corrected"
MSG_NOTE = "say in a note what the correction changes"
MSG_ATTACH = "attach the certificate to the instrument first"
MSG_PASS = "to use {name}, pass certificate {file_id}"
MSG_PASS_BOTH = MSG_PASS + "; to keep {kept}, pass certificate {kept_id}"
MSG_OTHER_FILE = "that file is not a certificate this entry can use; read the instrument again"
MSG_VERSION = "to correct a calibration, pass expected_version, the version you read"
SAID_EARLIER = "No certificate attached since the last entry; to use an earlier file, pass its id"

_FIRST_DAY = date(1900, 1, 1)
_NAME_MAX = 80
UNNAMED = "unnamed file"
# a serial column lowers A to Z only on both databases, so the typed one is lowered the same way
_LOWER = str.maketrans(ascii_uppercase, ascii_lowercase)

_SERIAL_SQL = text(
    f"SELECT 1 FROM {INSTRUMENT_TABLE} i JOIN cur_core_record r ON r.id = i.id "
    "WHERE i.scope = :scope AND LOWER(i.serial) = :serial AND i.id <> :id "
    "AND r.voided = :no AND COALESCE(r.status, :active) <> :retired LIMIT 1"
)
_HISTORY_SQL = text(
    f"SELECT id, entry, on_date, interval_days, certificate_file_id FROM {CALIBRATION_TABLE} "
    "WHERE instrument_id = :id AND replaced = :no ORDER BY seq DESC LIMIT 2"
)
_ELIGIBLE_SQL = text(
    "SELECT f.file_id AS file_id, f.filename AS filename, f.uploaded_by AS uploaded_by, "
    "f.uploaded_at AS uploaded_at, e.seq AS seq, "
    "e.seq > (SELECT MAX(seq) FROM events WHERE stream_id = :id AND event_type IN "
    "('Instrument.Registered', 'Instrument.Calibrated', 'Instrument.CalibrationFailed')) AS fresh "
    "FROM cur_files f "
    "JOIN events e ON e.stream_id = f.file_id AND e.event_type = 'File.Uploaded' "
    "WHERE f.scope = :scope AND f.record_id = :id AND f.status = 'available' "
    "AND f.superseded_by IS NULL "
    "AND (f.content_type LIKE :image OR f.content_type = 'application/pdf') "
    f"AND NOT EXISTS (SELECT 1 FROM {CALIBRATION_TABLE} c WHERE c.instrument_id = :id "
    "AND c.certificate_file_id = f.file_id AND c.entry = :calibration AND c.replaced = :no) "
    "ORDER BY CASE WHEN f.content_type = 'application/pdf' THEN 0 ELSE 1 END, e.seq DESC"
)
_KEPT_SQL = text(
    "SELECT file_id, filename FROM cur_files WHERE file_id = :file "
    "AND status = 'available' AND superseded_by IS NULL"
)


def history(conn: Connection, instrument_id: str) -> list[Row[Any]]:
    """The newest two entries that no later one corrects, newest first."""
    return list(conn.execute(_HISTORY_SQL, {"id": instrument_id, "no": False}))


def certificates(conn: Connection, scope: str, instrument_id: str) -> list[Row[Any]]:
    """The files an entry may take now, PDFs first, then the newest. The caller has read the
    instrument as the viewer."""
    asked = {"scope": scope, "id": instrument_id, "image": "image/%"}
    asked |= {"calibration": CALIBRATION, "no": False}
    return list(conn.execute(_ELIGIBLE_SQL, asked))


def default_certificate(files: list[Row[Any]]) -> Row[Any] | None:
    """The one an offer carries: of those attached since the last entry of any kind."""
    return next((f for f in files if f.fresh), None)


def kept_certificate(conn: Connection, entry: Row[Any]) -> Row[Any] | None:
    """The file of a calibration that a correction of it may keep, when it is still good."""
    if entry.entry != CALIBRATION:
        return None
    return conn.execute(_KEPT_SQL, {"file": entry.certificate_file_id}).first()


def stored_name(typed: str) -> str:
    """A file name as it is kept: plain; one of control characters only is ``unnamed file``."""
    return plain(typed) or UNNAMED


def file_name(typed: str) -> str:
    """A file name as it is said: plain, quoted, a long one cut in the middle."""
    name = stored_name(typed)
    if len(name) > _NAME_MAX:
        name = f"{name[:60]}...{name[-12:]}"
    return quoted(name)


def _day(value: str) -> date:
    try:
        day = date.fromisoformat(value)
    except ValueError:
        raise PunchRuleError(MSG_DATE) from None
    if day < _FIRST_DAY:
        raise PunchRuleError(MSG_DATE)
    return day


def _past_day(ctx: Ctx[Any], value: str) -> date:
    """``value`` as a day that is not after today on the site."""
    day = _day(value)
    if day > sitetime.site_day(ctx.conn, ctx.cmd.scope, ctx.now):
        raise PunchRuleError(MSG_FUTURE_DATE)
    return day


def _midnight(ctx: Ctx[Any], day: date) -> str:
    """The midnight that starts ``day`` on the site, in UTC."""
    return iso_utc(sitetime.day_end(ctx.conn, ctx.cmd.scope, day - timedelta(days=1)))


def _check(ctx: Ctx[Any]) -> None:
    """Register and edit: the interval, and a serial number no other instrument in use has."""
    interval = ctx.cmd.interval_days
    if interval is not None and not 1 <= interval <= 3660:
        raise PunchRuleError(MSG_INTERVAL)
    if ctx.cmd.serial is None:
        return
    found = ctx.conn.execute(
        _SERIAL_SQL,
        {
            "scope": ctx.cmd.scope,
            "serial": ctx.cmd.serial.translate(_LOWER),
            "id": "" if ctx.target is None else ctx.target.id,
            "no": False,
            "active": ACTIVE,
            "retired": RETIRED,
        },
    )
    if found.first() is not None:
        raise PunchRuleError(MSG_SERIAL)


def _certificate(ctx: Ctx[Any], kept: Row[Any] | None = None) -> tuple[str | None, str | None]:
    """The id and name of the file the caller passed: an eligible one, or the one ``kept``."""
    given = ctx.cmd.certificate
    if given is None:
        return None, None
    usable = certificates(ctx.conn, ctx.cmd.scope, ctx.on.id) + ([] if kept is None else [kept])
    found = next((f for f in usable if f.file_id == given), None)
    if found is None:
        raise PunchRuleError(MSG_OTHER_FILE)
    return str(found.file_id), stored_name(str(found.filename))


def _prepare_calibration(ctx: Ctx[Any]) -> Step:
    cmd = ctx.cmd
    entries = history(ctx.conn, ctx.on.id)
    replaced, kept = None, None
    if cmd.corrects_last:
        if cmd.expected_version is None:  # else it may replace an entry its author never saw
            raise PunchRuleError(MSG_VERSION)
        # a Failed instrument's newest entry is its failure
        if not entries or entries[0].entry != CALIBRATION:
            raise PunchRuleError(MSG_NO_CORRECTION)
        if cmd.note is None:
            raise PunchRuleError(MSG_NOTE)
        replaced = entries.pop(0)
        kept = kept_certificate(ctx.conn, replaced)
    on = _past_day(ctx, cmd.calibrated_on)
    if entries and on < date.fromisoformat(entries[0].on_date):
        raise PunchRuleError(MSG_OLDER)
    interval = int(ctx.on.row["interval_days"] if replaced is None else replaced.interval_days)
    latest = on + timedelta(days=interval)
    due = latest if cmd.due_on is None else _day(cmd.due_on)
    if not on < due <= latest:
        raise PunchRuleError(MSG_DUE)
    file_id, name = _certificate(ctx, kept)
    if file_id is None:
        files = certificates(ctx.conn, cmd.scope, ctx.on.id)
        named = default_certificate(files) or max(files, key=lambda f: f.seq, default=None)
        first = named or kept
        if first is None:
            raise PunchRuleError(MSG_ATTACH)
        said = {"name": file_name(str(first.filename)), "file_id": first.file_id}
        if named is None or kept is None:
            raise PunchRuleError(MSG_PASS.format(**said))
        other = file_name(str(kept.filename))
        raise PunchRuleError(MSG_PASS_BOTH.format(**said, kept=other, kept_id=kept.file_id))
    return Step(
        values={
            "due_on": due.isoformat(),
            "interval_days": interval,
            "certificate_file_id": file_id,
            "certificate_name": name,
            "at": _midnight(ctx, on),
        }
    )


def _prepare_failure(ctx: Ctx[Any]) -> Step:
    on = _past_day(ctx, ctx.cmd.failed_on)
    entries = history(ctx.conn, ctx.on.id)
    if entries and on < date.fromisoformat(entries[0].on_date):
        raise PunchRuleError(MSG_OLDER)
    file_id, name = _certificate(ctx)
    values = {"certificate_file_id": file_id, "certificate_name": name, "at": _midnight(ctx, on)}
    values["severity"] = ctx.cmd.severity or "major"
    return _with_issue(ctx, values)


def _with_issue(ctx: Ctx[Any], values: dict[str, Any]) -> Step:
    """The calibration issue of a failure, raised in the same unit of work. Without one route in
    force for it the failure is still recorded, as a block is a safety act: ``issue_id`` is null
    and a person raises the issue by hand."""
    # here, as handlers.issue reads actions, which reads this module
    from tl_mod_quality.handlers.issue import adopted_route, handle_raise_issue

    cmd, target = ctx.cmd, ctx.on
    try:
        adopted_route(cmd.scope, "calibration")
    except PunchRuleError:
        return Step(values={**values, "issue_id": None})
    raised = handle_raise_issue(
        ctx.uow,
        RaiseIssue(
            actor=cmd.actor,
            source=cmd.source,
            scope=cmd.scope,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            issue_type="calibration",
            title=f"Calibration failed: {target.key} {target.title}"[:200],
            description=cmd.reason,
            severity=values["severity"],
            about_id=target.id,
        ),
    )
    return Step(values={**values, "issue_id": raised.stream_id}, made=tuple(raised.events))


def _prepare_retire(ctx: Ctx[Any]) -> Step:
    today = sitetime.site_day(ctx.conn, ctx.cmd.scope, ctx.now)
    return Step(values={"retired_on": today.isoformat()})


HOOKS = {
    "RegisterInstrument": CommandHooks(check=_check),
    "EditInstrument": CommandHooks(check=_check),
    "RecordCalibration": CommandHooks(prepare=_prepare_calibration),
    "FailCalibration": CommandHooks(prepare=_prepare_failure),
    "RetireInstrument": CommandHooks(prepare=_prepare_retire),
}


# --- the projection ------------------------------------------------------------------------------

_CALIBRATED_SQL = text(
    f"UPDATE {INSTRUMENT_TABLE} SET calibrated_on = :on, due_on = :due, failed_on = NULL, "
    "last_seq = :seq WHERE id = :id"
)
_FAILED_SQL = text(f"UPDATE {INSTRUMENT_TABLE} SET failed_on = :on, last_seq = :seq WHERE id = :id")
_REPLACE_SQL = text(
    f"UPDATE {CALIBRATION_TABLE} SET replaced = :yes, last_seq = :seq WHERE id = "
    f"(SELECT id FROM {CALIBRATION_TABLE} WHERE instrument_id = :instrument AND replaced = :no "
    "ORDER BY seq DESC LIMIT 1)"
)
_ENTRY_SQL = text(
    f"INSERT INTO {CALIBRATION_TABLE} (id, scope, instrument_id, entry, on_date, due_on, lab, "
    "certificate_no, certificate_file_id, certificate_name, interval_days, note, replaced, seq, "
    "last_seq) "
    "VALUES (:id, :scope, :instrument, :entry, :on, :due, :lab, :certificate_no, :file_id, "
    ":name, :interval, :note, :no, :seq, :seq)"
)


def _entry(conn: Connection, event: Event, entry: str, on: str, note: str | None) -> None:
    payload = event.payload
    conn.execute(
        _ENTRY_SQL,
        {
            "id": event.event_id,
            "scope": event.scope,
            "instrument": event.stream_id,
            "entry": entry,
            "on": on,
            "due": payload.get("due_on"),
            "lab": payload.get("lab"),
            "certificate_no": payload.get("certificate_no"),
            "file_id": payload.get("certificate_file_id"),
            "name": payload.get("certificate_name"),
            "interval": payload.get("interval_days"),
            "note": note,
            "no": False,
            "seq": event.seq,
        },
    )


def _calibrated(conn: Connection, event: Event) -> None:
    payload = event.payload
    row = {"id": event.stream_id, "seq": event.seq}
    on = payload["calibrated_on"]
    done = conn.execute(_CALIBRATED_SQL, {**row, "on": on, "due": payload["due_on"]})
    require_row(done.rowcount, INSTRUMENT_TABLE, event)
    if payload.get("corrects_last"):
        marked = {"instrument": event.stream_id, "yes": True, "no": False, "seq": event.seq}
        require_row(conn.execute(_REPLACE_SQL, marked).rowcount, CALIBRATION_TABLE, event)
    _entry(conn, event, CALIBRATION, on, payload.get("note"))


def _failed(conn: Connection, event: Event) -> None:
    on = event.payload["failed_on"]
    done = conn.execute(_FAILED_SQL, {"id": event.stream_id, "seq": event.seq, "on": on})
    require_row(done.rowcount, INSTRUMENT_TABLE, event)
    _entry(conn, event, FAILURE, on, event.payload["reason"])


APPLY = {INSTRUMENT_CALIBRATED: _calibrated, INSTRUMENT_FAILED: _failed}
