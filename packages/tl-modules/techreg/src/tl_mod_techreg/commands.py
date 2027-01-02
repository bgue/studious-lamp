"""The register commands (P2-REGISTER S1, S5, S6a, S6b): create, revise and replace one item, set a
subtree's class, apply an imported file, create the travelers under an item. ``VoidItem`` is
declared only: its model is the generated one.

Every model is ``extra="forbid"``. Every text has a length and is cleaned with ``tl_core.text``
before a handler reads it; typed text holds no record id. ``CreateItem`` has no class field (it
takes the parent's); only ``SetItemClass`` names a class.
"""

from __future__ import annotations

import re
from typing import Any, Literal, cast

from pydantic import ConfigDict, Field, field_validator
from tl_core.services.commands import Command
from tl_core.text import clean_text, refuse_record_ids

MAX_ID = 40
MAX_KEY = 64
MAX_PACK = 80
MAX_REVISION = 16
MAX_SOURCE_REF = 120
MAX_UNIT = 16
MAX_PSETS = 20
MAX_REASON = 500
ITEM_TYPE_PATTERN = r"^[a-z][a-z0-9_-]{0,31}\.[a-z][a-z0-9_-]{0,31}$"
QUANTITY_PATTERN = r"^[0-9]{1,12}(\.[0-9]{1,6})?$"
_PSET_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}(\.[a-z][a-z0-9_]{0,63}){0,2}$")


def _one_line(value: str) -> str:
    """A one-line text with something in it, no control or direction characters."""
    if not clean_text(value).strip():
        raise ValueError("text must not be blank")
    return value


def _free(value: str) -> str:
    """One line of typed text, which holds no record id."""
    return refuse_record_ids(_one_line(value))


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

    @field_validator("pack", "key", "local_no", "revision", "scope_item", "credit_unit")
    @classmethod
    def _text(cls, value: str | None) -> str | None:
        return None if value is None else _one_line(value)

    @field_validator("source_ref")
    @classmethod
    def _typed(cls, value: str | None) -> str | None:
        return None if value is None else _free(value)

    @field_validator("values")
    @classmethod
    def _values(cls, value: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        _checked_values(value)
        return value


def _checked_values(value: dict[str, dict[str, Any]] | None) -> dict[str, dict[str, Any]] | None:
    for name, props in (value or {}).items():
        if _PSET_NAME.fullmatch(name) is None:
            raise ValueError("a property set is named by a lower case name")
        if not props:
            raise ValueError("a property set needs a value")
        _clean_strings(props)
    return value


def _clean_strings(value: object) -> None:
    """Every string in a property value, at any depth, is one line of clean text."""
    if isinstance(value, str):
        clean_text(value)
    elif isinstance(value, dict):
        for inner in cast("dict[str, object]", value).values():
            _clean_strings(inner)
    elif isinstance(value, list):
        for inner in cast("list[object]", value):
            _clean_strings(inner)


class ReviseRegisterItem(_Strict):
    """Revise one item: its design revision label and what changed with it. ``parent_id`` and the
    key are never changed."""

    item: str = Field(min_length=1, max_length=MAX_ID)
    expected_version: int | None = None
    revision: str = Field(min_length=1, max_length=MAX_REVISION)
    source_ref: str | None = Field(default=None, min_length=1, max_length=MAX_SOURCE_REF)
    local_no: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    credit_qty: str | None = Field(default=None, pattern=QUANTITY_PATTERN)
    values: dict[str, dict[str, Any]] | None = Field(default=None, max_length=MAX_PSETS)

    @field_validator("revision", "local_no")
    @classmethod
    def _text(cls, value: str | None) -> str | None:
        return None if value is None else _one_line(value)

    @field_validator("source_ref")
    @classmethod
    def _typed(cls, value: str | None) -> str | None:
        return None if value is None else _free(value)

    @field_validator("values")
    @classmethod
    def _values(cls, value: dict[str, dict[str, Any]] | None) -> dict[str, dict[str, Any]] | None:
        return _checked_values(value)


class SupersedeItem(_Strict):
    """Replace one item by a new one. ``key`` is left out when the item type allocates it;
    ``values`` are laid over the values copied from the old item. ``parent_id`` is needed when the
    old parent is no longer Active."""

    item: str = Field(min_length=1, max_length=MAX_ID)
    expected_version: int | None = None
    key: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    reason: str = Field(min_length=1, max_length=MAX_REASON)
    local_no: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    revision: str | None = Field(default=None, min_length=1, max_length=MAX_REVISION)
    parent_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    values: dict[str, dict[str, Any]] | None = Field(default=None, max_length=MAX_PSETS)

    @field_validator("key", "local_no", "revision")
    @classmethod
    def _text(cls, value: str | None) -> str | None:
        return None if value is None else _one_line(value)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _free(value)

    @field_validator("values")
    @classmethod
    def _values(cls, value: dict[str, dict[str, Any]] | None) -> dict[str, dict[str, Any]] | None:
        return _checked_values(value)


class SetItemClass(_Strict):
    """Set the class of one item and of every item under it."""

    item: str = Field(min_length=1, max_length=MAX_ID)
    expected_version: int | None = None
    item_class: Literal["internal", "restricted"]
    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _text(cls, value: str) -> str:
        return _free(value)


class CreateTravelers(_Strict):
    """Create a traveler for the item ``under`` and for every Active item below it whose type has
    a route and that has none. The route, its version and its package come from the item's pack."""

    under: str = Field(min_length=1, max_length=MAX_ID)


class ApplyRegisterImport(_Strict):
    """Apply a register file: the rows are planned again under the applier and must give the plan
    ``plan_digest`` names. ``mapping`` is the map template, ``rows`` the file's rows as
    ``{line, cells, unreadable}`` (``imports/mapping.py``)."""

    pack: str = Field(min_length=1, max_length=MAX_PACK)
    mapping: dict[str, Any]
    rows: list[dict[str, Any]]
    plan_digest: str = Field(min_length=1, max_length=64)
    skip_invalid: bool = False
    run: str = Field(min_length=1, max_length=64)

    @field_validator("pack", "run")
    @classmethod
    def _text(cls, value: str) -> str:
        return _one_line(value)
