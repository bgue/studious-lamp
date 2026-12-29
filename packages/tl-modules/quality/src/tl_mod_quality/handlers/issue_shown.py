"""What a person is told about a step before acting on it from the issue (P2-QUAL Q3b).

A signer is shown all of what was recorded or does not sign: no text is cut, a long one goes on
over further lines. Every read is the actor's own, and what they may not read is not named.
"""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.auth.queries import find_account
from tl_core.routes import RouteDef
from tl_mod_route.handlers.common import Fact, attempt_facts
from tl_mod_route.handlers.step import view_of
from tl_mod_route.readiness import StepView
from tl_mod_route.route_source import step_def

from tl_mod_quality.insp_rules import failed_questions

MAX_SHOWN, MAX_LINE = 20, 300  # ``ActionOffer.shows``
#: Starts a line that goes on, so that text a person typed cannot pose as a line of its own.
GOES_ON = "... "
NOT_ANSWERED = "not answered"

_FILES_SQL = text("SELECT file_id, record_id FROM cur_files WHERE file_id IN :ids").bindparams(
    bindparam("ids", expanding=True)
)
_FORM_SQL = text(
    "SELECT r.key AS key, r.status AS status, s.author AS author, s.answers_json AS answers, "
    "t.form_fields_json AS fields, (SELECT e.source FROM events e WHERE e.stream_id = s.id "
    "AND e.event_type = 'Submission.Submitted' AND e.source LIKE 'mcp:%' "
    "ORDER BY e.seq DESC LIMIT 1) AS source "
    "FROM cur_forms_submission s "
    "JOIN cur_core_record r ON r.id = s.id "
    "LEFT JOIN cur_forms_template t ON t.id = s.template_id WHERE s.id = :id"
)
_CHANGED_SQL = text(
    "SELECT 1 FROM events WHERE stream_id = :form AND event_type IN "
    "('Submission.Submitted', 'Submission.Returned', 'Submission.Voided') "
    "AND seq > (SELECT seq FROM events WHERE event_id = :fact) LIMIT 1"
)
_RECORD_SQL = text("SELECT key FROM cur_core_record WHERE id = :id")


def plain(value: str) -> str:
    """``value`` as one plain line."""
    cleaned = "".join(
        " " if unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") else c for c in value
    )
    return " ".join(cleaned.split())


def wrap(value: str) -> list[str]:
    """``value`` as plain lines of at most 300 characters, all of it: broken at a space where
    there is one."""
    lines: list[str] = []
    rest, lead = plain(value), ""
    while len(lead) + len(rest) > MAX_LINE:
        room = MAX_LINE - len(lead)
        at = rest.rfind(" ", 1, room + 1)
        cut, after = (room, room) if at < 0 else (at, at + 1)
        lines.append(lead + rest[:cut])
        rest, lead = rest[after:], GOES_ON
    return [*lines, lead + rest]


def listed(route: RouteDef, key: str) -> str:
    """A step as ``name (key)``."""
    step = step_def(route, key)
    return plain(f"{key if step is None else step.name} ({key})")


def form_changed(conn: Connection, facts: Sequence[Fact]) -> bool:
    """Whether a form of these facts was sent again, returned or voided since it was recorded."""
    return any(
        fact.submission_id is not None
        and conn.execute(_CHANGED_SQL, {"form": fact.submission_id, "fact": fact.event_id}).first()
        is not None
        for fact in facts
    )


def _rows(value: Any) -> list[dict[str, Any]]:
    """A JSON column as a list of objects (SQLite gives text, Postgres a parsed value)."""
    parsed = json.loads(value) if isinstance(value, str | bytes) else value
    return [item for item in parsed or [] if isinstance(item, dict)]


def quoted(typed: str) -> str:
    """Text a person typed, between double quotes that it cannot close."""
    return '"' + typed.replace('"', "'") + '"'


def _value(conn: Connection, kind: object, value: Any) -> str | None:
    """One answer in words; ``None`` for a record the viewer may not read."""
    if value is None or not plain(str(value)):
        return NOT_ANSWERED
    if kind == "text":
        return quoted(str(value))
    many = value if isinstance(value, list) else [value]
    if kind == "multi":
        return ", ".join(map(str, many)) or "none"
    if kind == "photo":
        return f"files: {len(many)}"
    if kind == "signature":
        return "signed"
    if kind == "record":
        if confidentiality.is_hidden(conn, str(value)):
            return None
        row = conn.execute(_RECORD_SQL, {"id": str(value)}).first()
        return None if row is None or row.key is None else str(row.key)
    return str(value)


def _result(
    conn: Connection, answers: list[dict[str, Any]], fields: list[dict[str, Any]]
) -> str | None:
    """The answers of a form in the order of its questions; a failing one says so. ``None`` when
    one of them names a record the viewer may not read."""
    given = {str(a.get("q")): a for a in answers}
    failed = set(failed_questions(fields, answers))
    said: list[str] = []
    for field in fields:
        answer = given.get(str(field.get("id"))) or {}
        value = _value(conn, field.get("kind"), answer.get("value"))
        if value is None:
            return None
        note = str(answer.get("note") or "")
        said.append(
            f"{field.get('text')}: {value}"
            + (" (fails)" if field.get("id") in failed else "")
            + (f" ({quoted(note)})" if plain(note) else "")
        )
    return "; ".join(said)


def name_of(conn: Connection, actor: str) -> str:
    account = find_account(conn, username=actor.partition(":")[2])
    return actor if account is None else account.display_name


def _files_readable(conn: Connection, file_ids: Sequence[str]) -> bool:
    found = {str(r.file_id): str(r.record_id) for r in conn.execute(_FILES_SQL, {"ids": file_ids})}
    return all(i in found and not confidentiality.is_hidden(conn, found[i]) for i in file_ids)


def _form_line(conn: Connection, submission_id: str) -> str | None:
    if confidentiality.is_hidden(conn, submission_id):
        return None
    form = conn.execute(_FORM_SQL, {"id": submission_id}).first()
    if form is None:
        return None
    result = _result(conn, _rows(form.answers), _rows(form.fields))
    if result is None:
        return None
    by = f"by {name_of(conn, str(form.author))}"
    if form.source is not None:  # an agent once sent it (``proposals.source_for``: ``mcp:<id>``)
        by += f", proposed by {name_of(conn, 'agent:' + str(form.source).removeprefix('mcp:'))}"
    return f"form {form.key} ({form.status}, {by}): {result}"


def shown(
    conn: Connection, route: RouteDef, views: list[StepView], facts: list[Fact], key: str
) -> tuple[list[str], bool]:
    """The lines a signer of the step reads, as the current viewer, and whether they may read all
    of its evidence. What they may not read is said to be there and is not named."""
    lines: list[str] = []
    readable = True
    for fact in attempt_facts(facts, key, view_of(views, key).attempt):
        said = (
            f"{listed(route, key)}: recorded by {name_of(conn, fact.recorded_by)} at {fact.done_at}"
        )
        lines.append(said + ("" if fact.quantity is None else f", quantity {fact.quantity}"))
        hidden = False
        if fact.submission_id is not None:
            form = _form_line(conn, fact.submission_id)
            if form is None:
                hidden = True
            else:
                lines.append(form)
        if fact.file_ids:
            if _files_readable(conn, fact.file_ids):
                lines.append(f"photos: {len(fact.file_ids)}")
            else:
                hidden = True
        if fact.lot_ids:
            if any(confidentiality.is_hidden(conn, i) for i in fact.lot_ids):
                hidden = True
            else:
                lines.append(f"material lots: {len(fact.lot_ids)}")
        if hidden:
            lines.append("there is evidence here that you may not read")
            readable = False
    return [part for line in lines for part in wrap(line)], readable
