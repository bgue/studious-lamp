"""The register commands (P2-REGISTER S1): create one item.

Every model is ``extra="forbid"``. Every text has a length and is cleaned with ``tl_core.text``
before a handler reads it. The class of an item is never a field: ``CreateItem`` takes the parent's.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import ConfigDict, Field, field_validator
from tl_core.services.commands import Command
from tl_core.text import clean_text

MAX_ID = 40
MAX_KEY = 64
MAX_PACK = 80
MAX_REVISION = 16
MAX_SOURCE_REF = 120
MAX_UNIT = 16
MAX_PSETS = 20
ITEM_TYPE_PATTERN = r"^[a-z][a-z0-9_-]{0,31}\.[a-z][a-z0-9_-]{0,31}$"
QUANTITY_PATTERN = r"^[0-9]{1,12}(\.[0-9]{1,6})?$"
_PSET_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}(\.[a-z][a-z0-9_]{0,63}){0,2}$")


def _one_line(value: str) -> str:
    """A one-line text with something in it, no control or direction characters."""
    if not clean_text(value).strip():
        raise ValueError("text must not be blank")
    return value


class _Strict(Command):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class CreateItem(_Strict):
    """Create one register item (a field-added one when its type numbers its own items).

    ``key`` is required unless the item type's numbering is ``allocated``, and then it must be left
    out. ``scope_item`` is the key of the budget line the item belongs to. ``values`` are
    property-set values, ``{pset: {property: value}}``. The class is the parent's, never an
    input."""

    item_type: str = Field(pattern=ITEM_TYPE_PATTERN)
    pack: str = Field(min_length=1, max_length=MAX_PACK)  # name@version
    parent_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    key: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    local_no: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    revision: str | None = Field(default=None, min_length=1, max_length=MAX_REVISION)
    source_ref: str | None = Field(default=None, min_length=1, max_length=MAX_SOURCE_REF)
    scope_item: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    values: dict[str, dict[str, Any]] = Field(default_factory=dict, max_length=MAX_PSETS)
    credit_qty: str | None = Field(default=None, pattern=QUANTITY_PATTERN)
    credit_unit: str | None = Field(default=None, min_length=1, max_length=MAX_UNIT)

    @field_validator(
        "pack", "key", "local_no", "revision", "source_ref", "scope_item", "credit_unit"
    )
    @classmethod
    def _text(cls, value: str | None) -> str | None:
        return None if value is None else _one_line(value)

    @field_validator("values")
    @classmethod
    def _values(cls, value: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        for name, props in value.items():
            if _PSET_NAME.fullmatch(name) is None:
                raise ValueError("a property set is named by a lower case name")
            if not props:
                raise ValueError("a property set needs a value")
        return value
