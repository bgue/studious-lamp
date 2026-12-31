"""The completions module's line-level report (``tl report completions``; P2-COMPLETIONS T5).

One row per ITR step of each member tag of each subsystem the viewer reads, and one row for a
member tag with no ITR traveler. The subsystems are filtered in their own statement; the members,
their travelers and the status are the subsystem page's own reads, so the two cannot disagree. No
person's name and no record id is a column.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.modules import Report
from tl_mod_route.route_source import step_def

from tl_mod_completions import MODULE
from tl_mod_completions.members import Planned, plan_itrs
from tl_mod_completions.names import KIND_SUBSYSTEM, SYSTEM_TABLE
from tl_mod_completions.sections import status_of

VIEW_WORD: Final = "completions.view"
COLUMNS: Final = (
    "system", "subsystem", "tag", "class", "status", "step", "form", "attempt", "step_state",
)  # fmt: skip


def _check_view(conn: Connection, viewer: confidentiality.Viewer, scope: str) -> None:
    require_word(
        conn,
        holder_for_actor(conn, viewer.actor),
        scope=scope,
        module=MODULE,
        word=normalise_word(VIEW_WORD),
        what=VIEW_WORD,
    )


def _subsystems(
    conn: Connection, scope: str, viewer: confidentiality.Viewer
) -> list[tuple[str, str, str]]:
    """``(parent key, key, id)`` by key. A parent the viewer may not read gives no key."""
    own, own_bound = confidentiality.not_hidden("r.id", viewer)
    parent, parent_bound = confidentiality.not_hidden("p.id", viewer)
    statement = text(
        f"SELECT p.key AS system, r.key AS subsystem, s.id FROM {SYSTEM_TABLE} s "
        "JOIN cur_core_record r ON r.id = s.id "
        f"LEFT JOIN cur_core_record p ON p.id = s.parent_id AND p.scope = r.scope AND {parent} "
        f"WHERE s.kind = :kind AND r.scope = :scope AND r.voided = :voided AND {own}"
    )
    params = {"kind": KIND_SUBSYSTEM, "scope": scope, "voided": False}
    found = conn.execute(statement, {**params, **own_bound, **parent_bound})
    made = [(str(r.system or ""), str(r.subsystem), str(r.id)) for r in found]
    return sorted(made, key=lambda row: row[1:])


def _steps(planned: Planned) -> list[dict[str, Any]]:
    """The step columns of one tag; a tag with no ITR traveler has none."""
    traveler = planned.traveler
    if planned.state != "itrs" or traveler is None:
        return []
    made: list[dict[str, Any]] = []
    for step in traveler.steps:
        declared = None if traveler.route is None else step_def(traveler.route, step.key)
        form = "" if declared is None or declared.evidence is None else declared.evidence.form
        made.append(
            {"step": step.key, "form": form, "attempt": step.attempt, "step_state": step.state}
        )
    return made


def completion_rows(
    conn: Connection, scope: str, viewer: confidentiality.Viewer
) -> Iterator[Mapping[str, Any]]:
    _check_view(conn, viewer, scope)
    for system, subsystem, system_id in _subsystems(conn, scope, viewer):
        for planned in plan_itrs(conn, scope, system_id):
            tag = {
                "system": system,
                "subsystem": subsystem,
                "tag": planned.member.number,
                "class": planned.member.class_code or "",
                "status": status_of(planned),
            }
            for step in _steps(planned) or [{}]:
                yield {**tag, **step}


REPORTS: Final = (Report("completions", "Completions ITRs", COLUMNS, completion_rows),)
