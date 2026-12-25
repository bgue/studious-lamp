"""The computed tables of an item's page (P2-REGISTER T05): the roll-up of the confirmed steps under
it and the inspection and test plan of its type (``views.py``). ``read_register`` calls
``item_sections`` after the item has passed the viewer's filter and inside ``use_viewer``, so
nothing here names a viewer or a word. A table with no row is left out, and nothing says so.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from sqlalchemy import Connection
from tl_core.kit.reads import KitSection
from tl_core.services.errors import RecordNotFoundError

from tl_mod_techreg.rules import package_of_item
from tl_mod_techreg.views import itp, rollup

ROLLUP_HEADING: Final = "Progress under this item (steps of the route in force)"
ROLLUP_NOTE: Final = "A step a traveler does not have is left out of its total."
ROLLUP_COLUMNS: Final = ("Type", "Items", "With a traveler", "Step", "Confirmed")
ITP_HEADING: Final = "Inspection and test plan (route in force)"
ITP_COLUMNS: Final = ("Step", "Point", "Party", "Checklist")


def item_sections(conn: Connection, scope: str, row: Mapping[str, Any]) -> list[KitSection]:
    """``row`` is the item's register row (``id``, ``item_type``, ``pack``)."""
    made = (_progress(conn, scope, row), _plan(conn, scope, str(row["item_type"])))
    return [section for section in made if section is not None]


def _progress(conn: Connection, scope: str, row: Mapping[str, Any]) -> KitSection | None:
    try:
        found = rollup(conn, scope, str(row["id"]))
    except RecordNotFoundError:
        return None
    if not found.rows:
        return None
    # a type's label is the item's pack's; a type that pack does not name shows its code
    doc = package_of_item(scope, str(row["pack"]))
    labels = {} if doc is None else {kind.key: kind.label for kind in doc.item_types}
    rows = tuple(
        (
            labels.get(kind.item_type, kind.item_type),
            str(kind.items),
            str(kind.with_traveler),
            step.name,
            f"{step.confirmed} of {step.total}",
        )
        for kind in found.rows
        for step in kind.steps
    )
    return KitSection("rollup", ROLLUP_HEADING, ROLLUP_NOTE, ROLLUP_COLUMNS, rows)


def _plan(conn: Connection, scope: str, item_type: str) -> KitSection | None:
    try:
        found = itp(conn, scope, item_type)
    except RecordNotFoundError:  # no pack in force has the type
        return None
    if not found:
        return None
    rows = tuple((r.name, r.point, r.party, r.checklist) for r in found)
    return KitSection("itp", ITP_HEADING, "", ITP_COLUMNS, rows)
