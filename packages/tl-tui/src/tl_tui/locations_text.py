"""The Locations section of the record screen's Details tab: where a record sits in a model or on
a drawing (P2-MOD2-T08).

Pure functions over ``LocationsBody`` plus one read through ``ClientInterface``. No ``textual`` or
``rich`` here: the widget draws the rows. The section is omitted when there is nothing to say; a
hit that cannot be opened in a browser gets no address line (a pane hit has no terminal address).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from tl_core.locators.contract import LocatorConfigError, LocatorUnavailable

from tl_tui.details import RECORD_SECTION, TECHNICAL_SECTION, DetailRow, table_rows
from tl_tui.errors import CLIENT_ERRORS

if TYPE_CHECKING:
    from tl_api.routes.locations import LocationHitBody, LocationsBody

SECTION = "Locations"
UNAVAILABLE_TEXT = "Locations are not available now; try again."
MORE_TEXT = "More places exist than are shown."
SETTING_KEY = "api.public_base_url"
DASH = "—"  # an empty cell
COLUMNS = ("Kind", "Name", "Matched on")
CONFIDENCE_COLUMN = "Confidence"
KIND_TEXT = {"model": "Model", "drawing": "Drawing"}
SCHEMES = ("http://", "https://")
PATH_PREFIX = "/web/p/"


def _unsafe(ch: str) -> bool:
    """A character below U+0021 or U+007F (controls, space, DEL)."""
    return ord(ch) < 0x21 or ord(ch) == 0x7F


def browser_address(base: str, path: str) -> str | None:
    """``base`` and ``path`` joined as a browser address, or None when either is not a safe one.

    ``base`` must start with ``http://`` or ``https://``; ``path`` must start with ``/web/p/``;
    neither may hold a control character or a space. The address is plain text only.
    """
    if not base.startswith(SCHEMES) or not path.startswith(PATH_PREFIX):
        return None
    if any(_unsafe(ch) for ch in base + path):
        return None
    return base.rstrip("/") + path


def _or_dash(text: str) -> str:
    return text if text else DASH


def _hit_lines(hit: LocationHitBody, base: str, heading: str) -> list[DetailRow]:
    lines: list[DetailRow] = []
    if hit.notice:
        lines.append(DetailRow("", f"{hit.label}: {hit.notice}", section=heading))
    if hit.open.kind == "pdf" and hit.open.url:
        address = browser_address(base, hit.open.url)
        if address is not None:
            lines.append(DetailRow("", f"Open {hit.label}: {address}", section=heading))
    return lines


def rows_for(body: LocationsBody, base: str) -> list[DetailRow]:
    """The Locations section for ``body``; ``[]`` when there is no hit (or the body is not offered).

    ``base`` is the public address of the web client (``""`` when unset): it builds the address
    lines of the drawing hits and is not read here.
    """
    if not body.offered or not body.hits:
        return []
    heading = f"{SECTION} ({len(body.hits)})"
    with_confidence = any(hit.confidence is not None for hit in body.hits)
    columns = (*COLUMNS, CONFIDENCE_COLUMN) if with_confidence else COLUMNS
    table: list[list[str]] = []
    for hit in body.hits:
        cells = [KIND_TEXT.get(hit.kind, DASH), _or_dash(hit.label), _or_dash(hit.matched_on)]
        if with_confidence:
            cells.append(DASH if hit.confidence is None else f"{hit.confidence:.2f}")
        table.append(cells)
    rows = table_rows(heading, columns, table)
    for hit in body.hits:
        rows.extend(_hit_lines(hit, base, heading))
    if body.next_cursor:
        rows.append(DetailRow("", MORE_TEXT, section=heading))
    return rows


def _public_base(client: Any, project: str) -> str:
    """``api.public_base_url`` as text; ``""`` when the client cannot say or it is not text."""
    try:
        value = client.get_setting(SETTING_KEY, project=project or None).effective.value
    except (*CLIENT_ERRORS, NotImplementedError):
        return ""
    return value if isinstance(value, str) else ""


def location_rows(client: Any, project: str, record_id: str) -> list[DetailRow]:
    """The Locations section for one record, read through ``client``.

    A locator that is down or set up wrongly gives the section with one try-again line (no cause).
    A record the viewer may not read, a client without the call, or no access word gives no
    section. The public address is read only when some hit has a pdf address.
    """
    try:
        body = client.locations(record_id)
    except (LocatorUnavailable, LocatorConfigError):
        return [DetailRow("", UNAVAILABLE_TEXT, section=SECTION)]
    except (*CLIENT_ERRORS, NotImplementedError, ValueError):
        return []
    if not body.offered:
        return []
    base = ""
    if any(hit.open.kind == "pdf" and hit.open.url for hit in body.hits):
        base = _public_base(client, project)
    return rows_for(body, base)


def place_rows(rows: list[DetailRow], extra: list[DetailRow]) -> list[DetailRow]:
    """``extra`` before the first row of the ``Record`` or ``Technical details`` section, else at
    the end of ``rows``."""
    if not extra:
        return list(rows)
    for index, row in enumerate(rows):
        if row.section in (RECORD_SECTION, TECHNICAL_SECTION):
            return [*rows[:index], *extra, *rows[index:]]
    return [*rows, *extra]
