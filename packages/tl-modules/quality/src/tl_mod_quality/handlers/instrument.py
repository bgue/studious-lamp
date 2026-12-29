"""The rules of the instrument register (ADR-0050 decisions 6 to 8): hooks of ``kit.yaml``'s
``Instrument`` commands and the projection of the two calibration events.

The certificate is chosen here, never typed: the newest PDF or image attached to the instrument
since the last entry. It is never taken unseen: the caller passes the id of the file that was
shown to them, and a file attached since then is not the one the rule chooses.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import Connection, Row, text
from tl_core import sitetime
from tl_core.kit.common import require_row
from tl_core.kit.hooks import CommandHooks, Ctx, Step
from tl_core.ledger import Event, iso_utc

from tl_mod_quality.errors import PunchRuleError
from tl_mod_quality.handlers.issue_shown import quoted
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
MSG_OTHER_FILE = "another file was attached since; read it again"

_SERIAL_SQL = text(
    f"SELECT 1 FROM {INSTRUMENT_TABLE} i JOIN cur_core_record r ON r.id = i.id "
    "WHERE i.scope = :scope AND LOWER(i.serial) = LOWER(:serial) AND i.id <> :id "
    "AND r.voided = :no AND COALESCE(r.status, :active) <> :retired LIMIT 1"
)
_HISTORY_SQL = text(
    f"SELECT id, entry, on_date, certificate_file_id, certificate_name FROM {CALIBRATION_TABLE} "
    "WHERE instrument_id = :id AND replaced = :no ORDER BY seq DESC LIMIT 2"
)
_CERTIFICATE_SQL = text(
    "SELECT file_id, filename, uploaded_by, uploaded_at FROM cur_files f "
    "JOIN events e ON e.stream_id = f.file_id AND e.event_type = 'File.Uploaded' "
    "WHERE f.scope = :scope AND f.record_id = :id AND f.status = 'available' "
    "AND f.superseded_by IS NULL "
    "AND (f.content_type LIKE :image OR f.content_type = 'application/pdf') "
    "AND e.seq > (SELECT MAX(seq) FROM events WHERE stream_id = :id AND event_type IN "
    "('Instrument.Registered', 'Instrument.Calibrated', 'Instrument.CalibrationFailed')) "
    "ORDER BY e.seq DESC LIMIT 1"
)


def history(conn: Connection, instrument_id: str) -> list[Row[Any]]:
    """The newest two entries that no later one corrects, newest first."""
    return list(conn.execute(_HISTORY_SQL, {"id": instrument_id, "no": False}))


def chosen_certificate(conn: Connection, scope: str, instrument_id: str) -> Row[Any] | None:
    """The file the next entry takes now. The caller has read the instrument as the viewer."""
    asked = {"scope": scope, "id": instrument_id, "image": "image/%"}
    return conn.execute(_CERTIFICATE_SQL, asked).first()


def _day(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise PunchRuleError(MSG_DATE) from None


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
            "serial": ctx.cmd.serial,
            "id": "" if ctx.target is None else ctx.target.id,
            "no": False,
            "active": ACTIVE,
            "retired": RETIRED,
        },
    )
    if found.first() is not None:
        raise PunchRuleError(MSG_SERIAL)


def _certificate(ctx: Ctx[Any]) -> tuple[str | None, str | None]:
    """The id and name of the file the caller passed, which must be the one chosen now."""
    given = ctx.cmd.certificate
    if given is None:
        return None, None
    found = chosen_certificate(ctx.conn, ctx.cmd.scope, ctx.on.id)
    if found is None or found.file_id != given:
        raise PunchRuleError(MSG_OTHER_FILE)
    return str(found.file_id), str(found.filename)


def _prepare_calibration(ctx: Ctx[Any]) -> Step:
    cmd = ctx.cmd
    entries = history(ctx.conn, ctx.on.id)
    replaced = None
    if cmd.corrects_last:
        # a Failed instrument's newest entry is its failure
        if not entries or entries[0].entry != CALIBRATION:
            raise PunchRuleError(MSG_NO_CORRECTION)
        if cmd.note is None:
            raise PunchRuleError(MSG_NOTE)
        replaced = entries.pop(0)
    on = _past_day(ctx, cmd.calibrated_on)
    if entries and on < date.fromisoformat(entries[0].on_date):
        raise PunchRuleError(MSG_OLDER)
    latest = on + timedelta(days=int(ctx.on.row["interval_days"]))
    due = latest if cmd.due_on is None else _day(cmd.due_on)
    if not on < due <= latest:
        raise PunchRuleError(MSG_DUE)
    file_id, name = _certificate(ctx)
    if file_id is None:
        found = chosen_certificate(ctx.conn, cmd.scope, ctx.on.id)
        if found is not None:
            said = MSG_PASS.format(name=quoted(str(found.filename)), file_id=found.file_id)
            raise PunchRuleError(said)
        if replaced is None:
            raise PunchRuleError(MSG_ATTACH)
        file_id, name = replaced.certificate_file_id, replaced.certificate_name
    return Step(
        values={
            "due_on": due.isoformat(),
            "certificate_file_id": file_id,
            "certificate_name": name,
            "at": _midnight(ctx, on),
        }
    )


def _prepare_failure(ctx: Ctx[Any]) -> Step:
    on = _past_day(ctx, ctx.cmd.failed_on)
    file_id, name = _certificate(ctx)
    values = {"certificate_file_id": file_id, "certificate_name": name, "at": _midnight(ctx, on)}
    return Step(values=values)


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
    "certificate_no, certificate_file_id, certificate_name, note, replaced, seq, last_seq) "
    "VALUES (:id, :scope, :instrument, :entry, :on, :due, :lab, :certificate_no, :file_id, "
    ":name, :note, :no, :seq, :seq)"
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
