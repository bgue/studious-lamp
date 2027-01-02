"""The scan card of a traveler (P2-RT1 T3; the contract is ``tl_core.qr.types``).

A pure read under the viewer, built as the quality card is: inside ``confidentiality.use_viewer``
the hidden test comes first, then one scope and key lookup, then ``traveler_detail`` (which applies
the viewer filter itself). It never writes, never raises for a bad id, and answers ``None`` for a
record the viewer cannot read, a voided record, a record of another type and an id that is not a
record. The card names no account and touches no label text (ADR-0030 decision 8).

There is no provider for ``assign.Assignment``: a code on an assignment is three hops from its scope
item and the code register would list a code whose target is hidden (P2-RT1 D28).
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from datetime import datetime

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.qr.types import (
    MAX_BANNER_CHARS,
    MAX_TITLE_CHARS,
    MAX_VALUE_CHARS,
    ScanCard,
    ScanCardProvider,
    ScanLine,
    Tone,
)

from tl_mod_route.names import CLOSED, COMPLETE, DONE, HELD, READY, TRAVELER, VIEW, VOID
from tl_mod_route.views import StepRow, TravelerDetail, traveler_detail

#: The access word the viewer needs to read a traveler (``schema/settings/access-words.yaml``).
VIEW_WORD = VIEW

_LOOKUP = text(
    "SELECT scope, key FROM cur_core_record WHERE id = :id AND type = :type AND voided = :no"
)
_PROJECT = "project:"


def _reading(viewer: confidentiality.Viewer) -> AbstractContextManager[None]:
    """The read context of ``viewer``. ``use_viewer`` refuses the system viewer, which hides
    nothing: it reads through ``system_view`` instead (the same answers, no filter)."""
    return confidentiality.system_view() if viewer.system else confidentiality.use_viewer(viewer)


def _cut(value: str, limit: int) -> str:
    return value[:limit]


def _first(detail: TravelerDetail, state: str) -> StepRow | None:
    """The first step of ``state`` in file order."""
    return next((s for s in detail.steps if s.state == state), None)


def _banner(detail: TravelerDetail) -> tuple[str, Tone]:
    row = detail.row
    if row.state == VOID:
        return "VOID", "neutral"
    if row.state == CLOSED:
        return "CLOSED", "neutral"
    if row.state == COMPLETE:
        return "COMPLETE", "go"
    if _first(detail, HELD) is not None:
        return "HELD", "stop"
    ready = _first(detail, READY)
    if ready is not None:
        return _cut(f"NEXT: {ready.name}", MAX_BANNER_CHARS), "go"
    if _first(detail, DONE) is not None:
        return "WAITING FOR CONFIRM", "caution"
    return "NO STEP READY", "caution"


def _quantity(step: StepRow) -> str | None:
    """``<quantity_planned> <unit>`` of the next step; a missing amount leaves the line out."""
    if step.quantity_planned is None:
        return None
    return step.quantity_planned if step.unit is None else f"{step.quantity_planned} {step.unit}"


def _lines(detail: TravelerDetail) -> list[ScanLine]:
    """Label and value pairs in a fixed order; a missing value is left out, never ``None``."""
    row = detail.row
    ready = _first(detail, READY)
    held = _first(detail, HELD)
    held_text = None
    if held is not None:
        held_text = held.name if held.held_reason is None else f"{held.name}: {held.held_reason}"
    pairs: list[tuple[str, str | None]] = [
        ("Route", f"{row.route_id} v{row.route_version}"),
        ("Item", row.subject_key),
        ("Steps", f"{row.steps_confirmed} of {row.steps_total} confirmed"),
        ("Next step", None if ready is None else ready.name),
        ("Instruction", None if ready is None or not ready.instruction else ready.instruction),
        ("Quantity", None if ready is None else _quantity(ready)),
        ("Place", row.location_ref),
        ("Held", held_text),
    ]
    return [
        ScanLine(label=label, value=_cut(value, MAX_VALUE_CHARS)) for label, value in pairs if value
    ]


def _title(detail: TravelerDetail) -> str:
    row = detail.row
    return _cut(row.subject_title or row.subject_key or row.key, MAX_TITLE_CHARS)


def _open_path(scope: str, key: str) -> str | None:
    """The traveler page of the project; a scope without the ``project:`` prefix has no page."""
    if not scope.startswith(_PROJECT):
        return None
    return f"/web/p/{scope.removeprefix(_PROJECT)}/travelers/{key}"


def _card(detail: TravelerDetail, scope: str, now: datetime) -> ScanCard:
    banner, tone = _banner(detail)
    row = detail.row
    return ScanCard(
        record_type=TRAVELER,
        key=row.key,
        title=_title(detail),
        banner=_cut(banner, MAX_BANNER_CHARS),
        tone=tone,
        as_of=now,
        valid_until=None,
        lines=_lines(detail),
        open_path=_open_path(scope, row.key),
    )


class TravelerScanCard:
    """The scan card provider of ``route.Traveler``."""

    record_type = TRAVELER
    view_word = VIEW_WORD

    def card(
        self,
        conn: Connection,
        record_id: str,
        viewer: confidentiality.Viewer,
        now: datetime,
    ) -> ScanCard | None:
        with _reading(viewer):
            if confidentiality.is_hidden(conn, record_id, viewer):
                return None
            found = conn.execute(_LOOKUP, {"id": record_id, "type": TRAVELER, "no": False}).first()
            if found is None:
                return None
            scope = str(found.scope)
            detail = traveler_detail(conn, scope, str(found.key), viewer=viewer, cited=False)
        if detail is None:
            return None
        return _card(detail, scope, now)


def provider() -> ScanCardProvider:
    """The entry point ``throughline.scan_cards`` names for ``route.Traveler``."""
    return TravelerScanCard()
