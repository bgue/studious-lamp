"""Which certification is current, which is past, and which was in force on a day (P2-SCH2).

Pure: no I/O, no clock. ``rows`` are the certifications of one schedule. Nothing is stored about
"current" or "past": the highest number of a kind is its current certification and every lower
number of that kind is past. A certification is never withdrawn, so a number only ever loses
the title to a higher one.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Literal

from tl_mod_schedule.registry import CertificationRow

_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
Status = Literal["current", "past"]


def current_numbers(rows: Sequence[CertificationRow]) -> dict[str, int]:
    """The highest certification number of each kind."""
    best: dict[str, int] = {}
    for row in rows:
        if row.number > best.get(row.kind, 0):
            best[row.kind] = row.number
    return best


def status_of(row: CertificationRow, rows: Sequence[CertificationRow]) -> Status:
    """``current`` when no higher number of the same kind exists, else ``past``."""
    return "current" if row.number >= current_numbers(rows).get(row.kind, 0) else "past"


def superseded_by(row: CertificationRow, rows: Sequence[CertificationRow]) -> int | None:
    """The next higher number of the same kind, or ``None`` when ``row`` is current."""
    higher = [r.number for r in rows if r.kind == row.kind and r.number > row.number]
    return min(higher) if higher else None


def _at(value: str) -> datetime:
    """A stored ``certified_at`` (ISO-8601, UTC) as a value to compare, never as text."""
    moment = datetime.fromisoformat(value)
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def in_force_on(
    rows: Sequence[CertificationRow], day: str, *, kind: str | None = None
) -> list[CertificationRow]:
    """Per kind, the highest number certified on or before ``day`` (to its last minute, UTC).

    Sorted by kind.

    A certification counts on the day its UTC date says, compared as dates; one made at 00:00 of
    the next day is out.

    Raises ``ValueError`` for a day that is not a date (``2026-02-30``). A day before the first
    certification gives ``[]``.
    """
    if _DAY.fullmatch(day) is None:
        raise ValueError("day must be YYYY-MM-DD")
    last = date(int(day[:4]), int(day[5:7]), int(day[8:]))  # ValueError for 2026-02-30
    held: dict[str, CertificationRow] = {}
    for row in rows:
        if (kind is not None and row.kind != kind) or _at(row.certified_at).date() > last:
            continue
        if row.kind not in held or row.number > held[row.kind].number:
            held[row.kind] = row
    return [held[k] for k in sorted(held)]
