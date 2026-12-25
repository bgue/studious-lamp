"""The computed tables of an item's page (P2-REGISTER T05): the roll-up of the confirmed steps under
it and the inspection and test plan of its type (``views.py``). ``read_register`` calls
``item_sections`` after the item has passed the viewer's filter and inside ``use_viewer``, so
nothing here names a viewer or a word. A table with no row is left out, and nothing says so.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any, Final

from sqlalchemy import Connection
from tl_core.kit.reads import KitSection
from tl_core.services.errors import RecordNotFoundError

from tl_mod_techreg.views import itp, rollup

ROLLUP_HEADING: Final = "Progress under this item (steps of the route in force)"
ROLLUP_NOTE: Final = "A step a traveler does not have is left out of its total."
ROLLUP_COLUMNS: Final = ("Type", "Items", "With a traveler", "Step", "Confirmed")
UNREAD_NOTE: Final = "{count} could not be read."
ITP_HEADING: Final = "Inspection and test plan (route in force)"
ITP_COLUMNS: Final = ("Step", "Point", "Party", "Checklist")


def item_sections(conn: Connection, scope: str, row: Mapping[str, Any]) -> list[KitSection]:
    """``row`` is the item's register row (``id``, ``item_type``, ``pack``)."""
    made = (_progress(conn, scope, row), _plan(conn, scope, row))
    return [section for section in made if section is not None]


def _progress(conn: Connection, scope: str, row: Mapping[str, Any]) -> KitSection | None:
    try:
        found = rollup(conn, scope, str(row["id"]))
    except RecordNotFoundError:
        return None
    if not found.rows:
        return None
    # two packs with one label: the pack's name stands behind it
    labelled = Counter(kind.label for kind in found.rows)
    rows = tuple(
        (
            kind.label if labelled[kind.label] == 1 else f"{kind.label} ({kind.package})",
            str(kind.items),
            str(kind.with_traveler),
            step.name,
            f"{step.confirmed} of {step.total}",
        )
        for kind in found.rows
        for step in kind.steps
    )
    unread = sum(kind.unread for kind in found.rows)
    note = f"{ROLLUP_NOTE} {UNREAD_NOTE.format(count=unread)}" if unread else ROLLUP_NOTE
    return KitSection("rollup", ROLLUP_HEADING, note, ROLLUP_COLUMNS, rows)


def _plan(conn: Connection, scope: str, row: Mapping[str, Any]) -> KitSection | None:
    try:
        found = itp(conn, scope, str(row["pack"]), str(row["item_type"]))
    except RecordNotFoundError:  # the item's pack is not in force or has not the type
        return None
    if not found:
        return None
    rows = tuple((r.name, r.point, r.party, r.checklist) for r in found)
    return KitSection("itp", ITP_HEADING, "", ITP_COLUMNS, rows)
