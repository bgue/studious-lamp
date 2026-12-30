"""Helpers the assign handlers share: scope, the viewer-filtered assignment lookup, its lines."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.uow import UnitOfWork
from tl_mod_route.handlers.common import (
    append,
    correlated,
    move,
    record_state,
    silent,
    version_of,
)

from tl_mod_assign.errors import MSG_SCOPE, MSG_UNKNOWN, AssignRuleError
from tl_mod_assign.names import (
    ASSIGNMENT_TABLE,
    LINE_STEP,
    LINE_TABLE,
    OFFERED,
)

_ROW_SQL = text(
    "SELECT a.id, a.scope, a.traveler_id, a.assignee_kind, a.assignee_id, a.offered_by, "
    "a.window_start, a.window_end, a.shift, a.counter_start, a.counter_end, a.counter_shift, "
    "r.voided AS voided "
    f"FROM {ASSIGNMENT_TABLE} a JOIN cur_core_record r ON r.id = a.id WHERE a.id = :id"
)
_LINES_SQL = text(
    f"SELECT line_no, kind, traveler_id, step_key FROM {LINE_TABLE} "
    "WHERE assignment_id = :id ORDER BY line_no"
)

__all__ = [
    "Assignment",
    "StepLine",
    "append",
    "correlated",
    "load_assignment",
    "move",
    "require_project",
    "silent",
    "version_of",
]


@dataclass(frozen=True)
class StepLine:
    traveler_id: str
    step_key: str


@dataclass(frozen=True)
class Assignment:
    id: str
    scope: str
    traveler_id: str | None
    assignee_kind: str
    assignee_id: str
    offered_by: str
    state: str
    step_lines: tuple[StepLine, ...]
    window_start: str
    window_end: str
    shift: str | None
    #: The proposed window while one is countered; ``None`` otherwise.
    counter_start: str | None
    counter_end: str | None
    counter_shift: str | None


def _text(value: object) -> str | None:
    return None if value is None else str(value)


def require_project(cmd: Command) -> None:
    if not cmd.scope.startswith("project:"):
        raise AssignRuleError(MSG_SCOPE)


def load_assignment(uow: UnitOfWork, scope: str, assignment_id: str) -> Assignment:
    """The assignment in ``scope``, read as the current viewer; one text for hidden, absent, voided,
    of another type and another project's."""
    conn: Connection = uow.conn()
    try:
        confidentiality.require_visible(conn, assignment_id)
    except RecordNotFoundError:
        raise RecordNotFoundError(MSG_UNKNOWN) from None
    row = conn.execute(_ROW_SQL, {"id": assignment_id}).mappings().first()
    if row is None or row["scope"] != scope or bool(row["voided"]):
        raise RecordNotFoundError(MSG_UNKNOWN)
    lines = conn.execute(_LINES_SQL, {"id": assignment_id}).mappings().all()
    return Assignment(
        id=str(row["id"]),
        scope=str(row["scope"]),
        traveler_id=None if row["traveler_id"] is None else str(row["traveler_id"]),
        assignee_kind=str(row["assignee_kind"]),
        assignee_id=str(row["assignee_id"]),
        offered_by=str(row["offered_by"]),
        state=record_state(conn, assignment_id, OFFERED),
        step_lines=tuple(
            StepLine(str(line["traveler_id"]), str(line["step_key"]))
            for line in lines
            if line["kind"] == LINE_STEP
        ),
        window_start=str(row["window_start"]),
        window_end=str(row["window_end"]),
        shift=_text(row["shift"]),
        counter_start=_text(row["counter_start"]),
        counter_end=_text(row["counter_end"]),
        counter_shift=_text(row["counter_shift"]),
    )
