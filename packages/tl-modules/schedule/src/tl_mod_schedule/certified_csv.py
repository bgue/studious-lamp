"""The columns of the certified schedule read API and the CSV writer that renders a page of them.

The column names are the contract downstream reports build on, so they are written once here.
The writer is pure: no file, no network, no clock. A text cell can come from an uploaded file
that anyone signed in can supply, so a text cell that starts with a spreadsheet formula character
is written with a leading apostrophe (injection, not legacy: ADR-0034 does not relax this).
"""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from typing import Final

ACTIVITY_COLUMNS: Final[tuple[str, ...]] = (
    "activity_id",
    "name",
    "wbs_id",
    "wbs_path",
    "calendar_id",
    "calendar_name",
    "status",
    "target_start",
    "target_finish",
    "early_start",
    "early_finish",
    "actual_start",
    "actual_finish",
    "percent_complete",
    "remaining_duration_days",
    "total_float_days",
    "critical",
)
RELATIONSHIP_COLUMNS: Final[tuple[str, ...]] = (
    "pred_activity_id",
    "succ_activity_id",
    "relationship_type",
    "lag_hours",
)
ACTIVITY_TEXT_COLUMNS: Final[frozenset[str]] = frozenset(
    {"activity_id", "name", "wbs_id", "wbs_path", "calendar_id", "calendar_name", "status"}
)
RELATIONSHIP_TEXT_COLUMNS: Final[frozenset[str]] = frozenset(
    {"pred_activity_id", "succ_activity_id", "relationship_type"}
)

#: The first characters that a spreadsheet reads as a formula (or as a tab or line break).
_FORMULA_LEADERS: Final[tuple[str, ...]] = ("=", "+", "-", "@", "\t", "\r")


def _number(value: float) -> str:
    """A float without exponent or trailing zeros (``2.5``, ``3``, ``0.07``, ``-2.5``)."""
    if not math.isfinite(value):
        return str(value)
    text = format(Decimal(repr(value)), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _cell(column: str, value: object, text_columns: frozenset[str]) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return _number(value)
    if isinstance(value, str) and column in text_columns and value.startswith(_FORMULA_LEADERS):
        return "'" + value
    return str(value)


def csv_text(
    columns: Sequence[str],
    rows: Iterable[Mapping[str, object]],
    text_columns: frozenset[str],
) -> str:
    """A header row and one CSV line per row, with ``\\r\\n`` line ends.

    A row that lacks a column, or holds one that is not in ``columns``, is a ``ValueError`` naming
    the column. Only the cells of ``text_columns`` get the formula guard; numbers never do.
    """
    wanted = frozenset(columns)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(list(columns))
    for row in rows:
        for column in columns:
            if column not in row:
                raise ValueError(f"row is missing column {column!r}")
        for column in row:
            if column not in wanted:
                raise ValueError(f"row has column {column!r} that is not in the columns")
        writer.writerow([_cell(column, row[column], text_columns) for column in columns])
    return out.getvalue()
