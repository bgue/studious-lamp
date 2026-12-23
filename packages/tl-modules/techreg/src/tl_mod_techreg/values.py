"""What a revise changes, as a pure function: ``ReviseRegisterItem`` writes it and the import plan
shows it (S6b), so the two never differ. Also the ``local_no`` rule both share."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from tl_core.services.errors import PsetValidationError

from tl_mod_techreg.commands import QUANTITY_PATTERN
from tl_mod_techreg.errors import MSG_CREDIT
from tl_mod_techreg.rules import ItemTypeRule, Layer

KEY_STATUSES = ("ok", "violation")
_PSETS = "psets."
_QUANTITY = re.compile(QUANTITY_PATTERN)
#: The numbering kinds that make a key from the parent's key and the local number.
_FROM_PARENT = frozenset({"composed", "allocated"})


@dataclass(frozen=True)
class Value:
    """One property value of an input or of a record, with the layer ``SetPsetValues`` writes."""

    path: tuple[str, ...]  # below ``psets``
    pset: str
    layer: Layer
    key: str
    value: Any


def checked_quantity(qty: str | None) -> str | None:
    if qty is not None and _QUANTITY.fullmatch(qty) is None:
        raise PsetValidationError(MSG_CREDIT, [])
    return qty


def placed(path: list[str], value: Any) -> Value:
    if path[0] == "prj":
        return Value(tuple(path), ".".join(path[:2]), "project", ".".join(path[2:]), value)
    key = ".".join(path[1:])
    layer: Layer = "custom" if path[1] == "x" else "standard"
    return Value(tuple(path), path[0], layer, key, value)


def given_values(values: Mapping[str, Mapping[str, Any]] | None) -> list[Value]:
    return [
        placed([*pset.split("."), *key.split(".")], value)
        for pset, props in sorted((values or {}).items())
        for key, value in sorted(props.items())
    ]


def value_at(psets: Mapping[str, Any], path: tuple[str, ...]) -> Any:
    found: Any = psets
    for part in path:
        if not isinstance(found, dict):
            return None
        found = found.get(part)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return found  # pyright: ignore[reportUnknownVariableType]


def source_path(rule: ItemTypeRule | None) -> tuple[str, ...] | None:
    """The path below ``psets`` the type reads its quantity from, if it reads one."""
    source = None if rule is None else rule.credit.source
    if source is None or not source.startswith(_PSETS):
        return None
    return tuple(source.removeprefix(_PSETS).split("."))


def local_no_refused(
    rule: ItemTypeRule | None,
    key: str,
    parent_key: str | None,
    old: str | None,
    new: str,
) -> bool:
    """Whether ``local_no`` may not become ``new``: the item's key is composed or allocated, so it
    must still read ``{parent.key}-{local_no}`` (Q16). With no adopted rules the key's own shape
    says whether it was made that way."""
    if new == old:
        return False
    if rule is None:
        return old is not None and key == f"{parent_key}-{old}"
    if not _FROM_PARENT & {rule.numbering.rule, rule.numbering.field}:
        return False
    return key != f"{parent_key}-{new}"


def item_changes(
    old: Mapping[str, Any],
    psets: Mapping[str, Any],
    rule: ItemTypeRule | None,
    *,
    revision: str | None,
    local_no: str | None = None,
    credit_qty: str | None = None,
    values: Mapping[str, Mapping[str, Any]] | None = None,
    key_status: str | None = None,
    pattern_code: str | None = None,
) -> tuple[dict[str, list[Any]], list[Value]]:
    """``({field: [before, after]}, changed property values)`` of a revise of an item whose typed
    fields are ``old``. A ``None`` argument (but for ``revision``) changes nothing."""
    changed = [v for v in given_values(values) if value_at(psets, v.path) != v.value]
    qty, unit = old["credit_qty"], old["credit_unit"]
    source = source_path(rule)
    if credit_qty is not None:
        qty, unit = credit_qty, unit if rule is None else rule.credit.unit
    elif rule is not None and source is not None and any(v.path == source for v in changed):
        found = next(v.value for v in changed if v.path == source)
        qty = checked_quantity(None if found is None else str(found))
        unit = rule.credit.unit
    after: dict[str, Any] = {"revision": revision, "credit_qty": qty, "credit_unit": unit}
    if local_no is not None:
        after["local_no"] = local_no
    if key_status:
        if key_status not in KEY_STATUSES:
            raise ValueError("a key is ok or in violation")
        after["key_status"] = key_status
    if pattern_code is not None:
        after["pattern_code"] = pattern_code
    changes = {name: [old[name], new] for name, new in after.items() if old[name] != new}
    for v in changed:
        changes["psets." + ".".join(v.path)] = [value_at(psets, v.path), v.value]
    return changes, changed
