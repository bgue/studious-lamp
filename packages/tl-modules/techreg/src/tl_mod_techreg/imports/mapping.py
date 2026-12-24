"""The map template of a register file and ``read_rows`` (design 3.1, D25: a file, no pack section).

```yaml
name: welds
item_type: piping.weld        # or a column with `to: type`
columns:
  - {column: Iso, to: parent}
  - {column: Weld, to: local_no}
  - {column: Rev, to: revision}
  - {column: Size, to: psets.weld.size_in, type: decimal}
ignore: [Remarks]
```

``to`` is ``type``, ``key``, ``local_no``, ``parent`` (the parent's key), ``revision``,
``credit_qty``, ``scope_item`` (the scope item's key), ``psets.<pset>.<property>``; ``type`` (of a
property column only) is ``string`` (default), ``decimal``, ``int`` or ``bool``; ``values`` (of a
property column only) turns the file's words into codes, ``{BUTT: BW}``: a cell is looked up before
``type``, and a word the table has not is taken as written. An unknown key is
refused. A blank cell leaves the field unset. A text of a row problem names the column and never
holds the cell.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from tl_core.text import has_forbidden_text

from tl_mod_techreg.commands import ITEM_TYPE_PATTERN, MAX_KEY, MAX_REVISION, QUANTITY_PATTERN
from tl_mod_techreg.errors import MSG_KEY_RESERVED

PSET_TARGET: Final = re.compile(r"psets\.([a-z][a-z0-9_]*)\.([a-z][a-z0-9_]*)")
FIELDS: Final = ("type", "key", "local_no", "parent", "revision", "credit_qty", "scope_item")
_LONGEST = {
    "key": MAX_KEY,
    "local_no": MAX_KEY,
    "parent": MAX_KEY,
    "revision": MAX_REVISION,
    "scope_item": MAX_KEY,
}
_TRUE = frozenset({"yes", "y", "true", "t", "1"})
_FALSE = frozenset({"no", "n", "false", "f", "0"})
_MAX_INTEGER = 2**53
_TYPE = re.compile(ITEM_TYPE_PATTERN)
_QUANTITY = re.compile(QUANTITY_PATTERN)
_SURROGATE = re.compile(r"[\ud800-\udfff]")
MAX_VALUES: Final = 200


class MappingError(ValueError):
    """A map template or a row list that cannot be used."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class ColumnMap(_Strict):
    column: str = Field(min_length=1, max_length=120)
    to: str
    type: Literal["string", "decimal", "int", "bool"] = "string"
    values: dict[str, str] = Field(default_factory=dict[str, str], max_length=MAX_VALUES)

    @field_validator("to")
    @classmethod
    def _target(cls, value: str) -> str:
        if value not in FIELDS and PSET_TARGET.fullmatch(value) is None:
            raise ValueError(f"to must be one of {', '.join(FIELDS)} or psets.<pset>.<property>")
        return value

    @field_validator("values")
    @classmethod
    def _words(cls, value: dict[str, str]) -> dict[str, str]:
        for text in (*value, *value.values()):  # what a cell can be: stripped, not blank
            if not text or text != text.strip() or _unreadable(text):
                raise ValueError("a word or a code is blank, padded or holds a control character")
        return value

    @model_validator(mode="after")
    def _typed(self) -> ColumnMap:
        if self.type != "string" and self.to in FIELDS:
            raise ValueError("only a property column takes a type")
        if self.values and self.to in FIELDS:
            raise ValueError("only a property column takes values")
        return self


class RegisterMapping(_Strict):
    name: str = Field(min_length=1, max_length=120)
    item_type: str | None = Field(default=None, max_length=65)
    columns: list[ColumnMap] = Field(min_length=1, max_length=200)
    ignore: list[str] = Field(default_factory=list[str], max_length=200)

    @model_validator(mode="after")
    def _consistent(self) -> RegisterMapping:
        targets = [c.to for c in self.columns]
        if len(set(targets)) != len(targets):
            raise ValueError("two columns map to one field")
        headers = [c.column for c in self.columns]
        if len(set(headers)) != len(headers):
            raise ValueError("a column is mapped twice")
        if set(headers) & set(self.ignore):
            raise ValueError("a column is both mapped and ignored")
        if (self.item_type is None) == ("type" not in targets):
            raise ValueError("give item_type or one column with to: type, not both")
        if self.item_type is not None and _TYPE.fullmatch(self.item_type) is None:
            raise ValueError("item_type is not an item type")
        if not {"key", "local_no"} & set(targets):
            raise ValueError("map a column to key or local_no")
        return self

    def header(self, target: str) -> str:
        """The file's name of the column that maps to ``target``, else ``target``."""
        return next((c.column for c in self.columns if c.to == target), target)

    def pset_header(self, pset: str) -> str:
        prefix = f"psets.{pset}."
        return next((c.column for c in self.columns if c.to.startswith(prefix)), f"psets.{pset}")


class FileRow(_Strict):
    """One data row as read: its line, its cells by header, the headers that could not be read."""

    line: int = Field(ge=1)
    cells: dict[str, str | None]
    unreadable: list[str] = Field(default_factory=list[str])


@dataclass(frozen=True)
class ImportRow:
    line: int
    item_type: str = ""
    key: str | None = None
    local_no: str | None = None
    parent: str | None = None
    revision: str | None = None
    credit_qty: str | None = None
    scope_item: str | None = None
    values: dict[str, dict[str, Any]] = field(default_factory=dict[str, dict[str, Any]])
    problems: tuple[str, ...] = ()


def _why(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or '(document)'}: {e['msg']}" for e in exc.errors()
    )


def parse_mapping(data: object) -> RegisterMapping:
    try:
        return RegisterMapping.model_validate(data)
    except ValidationError as exc:
        raise MappingError(f"the column map is not usable: {_why(exc)}") from None


def _unreadable(text: str) -> bool:
    return has_forbidden_text(text) or _SURROGATE.search(text) is not None


def _cell(column: ColumnMap, cell: str) -> tuple[Any, str | None]:
    """``(value, reason)`` of one non-blank cell."""
    # the rule of ``clean_text`` for every cell, property values too: refused, never replaced
    if _unreadable(cell):
        return None, "holds a control character"
    if column.to in FIELDS:
        if len(cell) > _LONGEST.get(column.to, len(cell)):
            return None, "too long"
        if column.to == "credit_qty" and _QUANTITY.fullmatch(cell) is None:
            return None, "not a quantity"
        if column.to in ("key", "parent") and "@" in cell:
            return None, MSG_KEY_RESERVED
        return cell, None
    cell = column.values.get(cell, cell)
    if column.type == "string":
        return cell, None
    if column.type == "bool":
        low = cell.lower()
        return (low in _TRUE, None) if low in _TRUE | _FALSE else (None, "not yes or no")
    wrong = "not a whole number" if column.type == "int" else "not a number"
    try:
        number = int(cell) if column.type == "int" else float(cell)
    except (ValueError, OverflowError):
        return None, wrong
    if not math.isfinite(number) or abs(number) > _MAX_INTEGER:
        return None, wrong
    return (int(number) if number == int(number) else number), None


def read_rows(rows: Sequence[object], mapping: RegisterMapping) -> list[ImportRow]:
    """``rows`` (``FileRow`` shapes) as ``ImportRow`` values, in order."""
    try:
        parsed = [FileRow.model_validate(r) for r in rows]
    except ValidationError as exc:
        raise MappingError(f"the rows are not usable: {_why(exc)}") from None
    if parsed:
        present = {name for row in parsed for name in row.cells}
        missing = [c.column for c in mapping.columns if c.column not in present]
        if missing:
            raise MappingError("the file lacks the column(s): " + ", ".join(missing))
    made: list[ImportRow] = []
    for row in parsed:
        fields: dict[str, Any] = {"item_type": mapping.item_type or ""}
        values: dict[str, dict[str, Any]] = {}
        problems: list[str] = []
        for column in mapping.columns:
            if column.column in row.unreadable:
                problems.append(f"{column.column}: holds a control character")
                continue
            cell = (row.cells.get(column.column) or "").strip()
            if not cell:
                continue
            value, reason = _cell(column, cell)
            if reason is not None:
                problems.append(f"{column.column}: {reason}")
                continue
            target = PSET_TARGET.fullmatch(column.to)
            if target is not None:
                values.setdefault(target.group(1), {})[target.group(2)] = value
            elif column.to == "type":
                fields["item_type"] = value
            else:
                fields[column.to] = value
        if not fields["item_type"] and not problems:
            problems.append(f"{mapping.header('type')}: blank")
        made.append(ImportRow(line=row.line, values=values, problems=tuple(problems), **fields))
    return made
