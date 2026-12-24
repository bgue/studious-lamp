"""A CSV or XLSX file as ``FileRow`` shapes (``tl-extract`` readers): no formula is evaluated and
no path or link in a cell is followed. The limits are checked before a cell is read as anything.

A line number is the file's for CSV: the first line of the record. ``tl-extract`` does not give
the sheet's own row number of an XLSX row, so there it counts the header and the data rows kept
(blank rows are not seen), and a message says "row" (``row_word``).
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any, Final

from tl_extract.csvgrid import decode_text, detect_delimiter, read_csv
from tl_extract.kinds import EXTENSION_KINDS, extension_of
from tl_extract.options import TableOptions, parse_options
from tl_extract.reading import Refusal, shown
from tl_extract.table import build_table
from tl_extract.xlsxgrid import read_xlsx

from tl_mod_techreg.errors import (
    MSG_TOO_LARGE,
    MSG_TOO_MANY_PROBLEMS,
    MSG_TOO_MANY_ROWS,
)
from tl_mod_techreg.imports.mapping import MappingError

MAX_BYTES: Final = 5 * 1024 * 1024
MAX_DATA_ROWS: Final = 5000


def _csv_lines(raw: bytes) -> list[int]:
    delimiter = detect_delimiter(raw, 1)
    reader = csv.reader(io.StringIO(decode_text(raw), newline=""), delimiter=delimiter, strict=True)
    lines: list[int] = []
    first = 1
    for record, cells in enumerate(reader, 1):
        if record > 1 and any(c.strip() for c in cells):
            lines.append(first)
        first = reader.line_num + 1
    return lines


def row_word(path: Path) -> str:
    """What the number of a row of ``path`` counts: ``line`` (CSV) or ``row`` (XLSX)."""
    return "row" if EXTENSION_KINDS.get(extension_of(path.name)) == "xlsx" else "line"


def read_file(path: Path, sheet: str | None = None) -> list[dict[str, Any]]:
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except OSError as exc:
        raise MappingError(f"{path.name}: cannot read file: {exc.strerror}") from None
    if len(raw) > MAX_BYTES:
        raise MappingError(MSG_TOO_LARGE)
    kind = EXTENSION_KINDS.get(extension_of(path.name))
    if kind not in ("csv", "xlsx"):
        raise MappingError("the file is not a CSV or XLSX file")
    try:
        options: TableOptions = parse_options({} if sheet is None else {"sheet": sheet})
        grid = read_xlsx(raw, options) if kind == "xlsx" else read_csv(raw, options)
        if len(grid.rows) - 1 > MAX_DATA_ROWS:
            raise MappingError(MSG_TOO_MANY_ROWS)
        table = build_table(grid, options)
        lines = _csv_lines(raw) if kind == "csv" else []
    except Refusal as exc:
        raise MappingError(exc.message) from None
    except MappingError:
        raise
    except Exception:  # a parser's own error can hold text of the file
        raise MappingError("the file could not be read as the format it claims to be") from None
    # past its limit the reader counts problems and blanks their cells without naming them
    if any(problem.code == "more_problems" for problem in table.problems):
        raise MappingError(MSG_TOO_MANY_PROBLEMS)
    unreadable: dict[int, list[str]] = {}
    for problem in table.problems:
        if problem.code == "control_character" and problem.row is not None:
            names = [n for n in table.columns if problem.message.startswith(f"{shown(n)}:")]
            unreadable.setdefault(problem.row, []).extend(names)
    return [
        {
            "line": lines[n - 1] if n <= len(lines) else n + 1,
            "cells": row,
            "unreadable": unreadable.get(n, []),
        }
        for n, row in enumerate(table.rows, 1)
    ]
