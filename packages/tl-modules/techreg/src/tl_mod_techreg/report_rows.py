"""The register's line-level report for ``tl report`` (P2-REGISTER T03).

One row per register item the viewer may read, with the confirmed steps of its live traveler. It
takes ``techreg.export`` and is refused to every agent, both before anything of the register is
read. Items come from the kit's register list and steps from ``live_step_states``, each filtered by
class in its own statement for the viewer passed in, so a hidden item is in no row and a hidden
parent is not named. Nothing here counts or marks what was left out. No record id is a column.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any, Final

from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.kit import reads
from tl_core.kit.common import due_day
from tl_core.modules import Report
from tl_mod_route.names import CONFIRMED
from tl_mod_route.subject_reads import SubjectTraveler, live_step_states

from tl_mod_techreg import MODULE
from tl_mod_techreg._kit import KIT
from tl_mod_techreg.names import EXPORT, LABEL

#: The page size the items are read with: the most the kit list gives.
_PAGE: Final = reads.MAX_LIMIT
#: What the three step columns say of a traveler whose steps could not all be read.
_UNREAD: Final = "unread"
COLUMNS: Final = (
    "key", "item_type", "parent", "revision", "state", "credit_qty", "credit_unit",
    "steps_confirmed", "steps_total", "confirmed", "reconfig_due",
)  # fmt: skip
#: Report column to the register list's column, where the names differ.
_SOURCE: Final = {"parent": "parent_key"}
_STEP_COLUMNS: Final = ("steps_confirmed", "steps_total", "confirmed")


def _check_export(conn: Connection, viewer: confidentiality.Viewer, scope: str) -> None:
    """``techreg.export`` on the project, and never an agent (the same refusal text)."""
    holder = holder_for_actor(conn, viewer.actor)
    word = normalise_word(EXPORT)
    if holder.kind == "agent":
        raise ForbiddenError(f"{EXPORT} needs the {word} access word for {MODULE} on {scope}")
    require_word(conn, holder, scope=scope, module=MODULE, word=word, what=EXPORT)


def _steps(found: SubjectTraveler | None) -> tuple[object, object, object]:
    """``(confirmed, included, names of the confirmed)``; all empty with no traveler."""
    if found is None:
        return None, None, None
    if not found.complete:
        return _UNREAD, _UNREAD, _UNREAD
    names = {} if found.route is None else {s.key: s.name for s in found.route.steps}
    done = [names.get(s.key, s.key) for s in found.steps if s.state == CONFIRMED]
    return len(done), len(found.planned), "; ".join(done)


def register_rows(
    conn: Connection, scope: str, viewer: confidentiality.Viewer
) -> Iterator[Mapping[str, Any]]:
    _check_export(conn, viewer, scope)
    record = KIT.record("Item")
    today = due_day(conn, scope)
    offset = 0
    while True:
        page = reads.list_register(
            conn, record, scope, today=today, limit=_PAGE, offset=offset, viewer=viewer
        )
        with confidentiality.use_viewer(viewer):  # it filters by the current viewer
            travelers = live_step_states(conn, [row["id"] for row in page.rows])
        for row in page.rows:
            line = {
                name: row[_SOURCE.get(name, name)] for name in COLUMNS if name not in _STEP_COLUMNS
            }
            line.update(zip(_STEP_COLUMNS, _steps(travelers.get(row["id"])), strict=True))
            yield line
        offset += len(page.rows)
        if not page.rows or offset >= page.total:
            return


REPORTS: Final[tuple[Report, ...]] = (Report("technical-register", LABEL, COLUMNS, register_rows),)
