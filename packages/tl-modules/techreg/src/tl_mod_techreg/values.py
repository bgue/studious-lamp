"""What a revise changes, as a pure function: ``ReviseRegisterItem`` writes it and the import plan
shows it (S6b), so the two never differ. Also the ``local_no`` rule both share."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from tl_core.kit.errors import KitRuleError
from tl_core.projection.pset import apply_values
from tl_core.services.errors import PsetValidationError
from tl_core.services.psets import BLOCKING_KEYWORDS
from tl_schema.effective import EffectiveSchema
from tl_schema.validation import validate_psets

from tl_mod_techreg.commands import QUANTITY_PATTERN
from tl_mod_techreg.errors import (
    MSG_CREDIT,
    MSG_NOT_A_PROPERTY,
    MSG_NOT_IN_LIST,
    MSG_NOT_THE_PATTERN,
    MSG_OUT_OF_RANGE,
    MSG_PACK_GONE,
    MSG_WRONG_TYPE,
)
from tl_mod_techreg.names import ITEM
from tl_mod_techreg.rules import ItemTypeRule, Layer, RuleOfItem

KEY_STATUSES = ("ok", "violation")
_PSETS = "psets."
_QUANTITY = re.compile(QUANTITY_PATTERN)
#: The numbering kinds that make a key from the parent's key and the local number.
_FROM_PARENT = frozenset({"composed", "allocated"})
#: The validator's keywords that a write accepts and marks (none is in ``BLOCKING_KEYWORDS``).
_MARKED = {
    "enum": MSG_NOT_IN_LIST,
    "minimum": MSG_OUT_OF_RANGE,
    "maximum": MSG_OUT_OF_RANGE,
    "pattern": MSG_NOT_THE_PATTERN,
}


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


def refused_values(
    schema: EffectiveSchema, values: Sequence[Value]
) -> list[tuple[tuple[str, ...], str]]:
    """``(path, reason)`` of each value of an item that ``SetPsetValues`` would refuse under
    ``schema``: a set or a property it has not (a file makes no custom field), or a value of the
    wrong type, by the validator and the keywords that write uses."""
    bad: list[tuple[tuple[str, ...], str]] = []
    incoming: dict[str, Any] = {}
    for v in values:
        pset = schema.find_pset(v.pset)
        if (
            pset is None
            or ITEM not in pset.applies_to
            or v.layer == "custom"
            or (v.layer == "project") != (pset.layer == "project")
            or v.key == "x"
            or pset.find(v.key) is None
        ):
            bad.append((v.path, MSG_NOT_A_PROPERTY))
        else:
            apply_values(incoming, v.pset, {v.key: v.value})
    bad += [
        (tuple(issue.path.split(".")[1:]), MSG_WRONG_TYPE)
        for issue in validate_psets(schema, ITEM, incoming)
        if issue.keyword in BLOCKING_KEYWORDS
    ]
    return bad


def marked_values(schema: EffectiveSchema, values: Sequence[Value]) -> list[tuple[Value, str]]:
    """``(value, reason)`` of each value that is stored and marks the item as not conforming.
    ``values`` are ones ``refused_values`` passed. A required value that is not there is none."""
    incoming: dict[str, Any] = {}
    for v in values:
        apply_values(incoming, v.pset, {v.key: v.value})
    found = {
        tuple(issue.path.split(".")[1:]): _MARKED[issue.keyword]
        for issue in validate_psets(schema, ITEM, incoming)
        if issue.keyword in _MARKED
    }
    return [(v, found[v.path]) for v in values if v.path in found]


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


def composes(rule: ItemTypeRule) -> bool:
    """Whether the type makes a key from the parent's key and the local number, by either door."""
    return bool(_FROM_PARENT & {rule.numbering.rule, rule.numbering.field})


def measured_anew(
    of: RuleOfItem, found: Any, qty: str | None, unit: str | None, *, taken_away: bool
) -> tuple[str | None, str]:
    """``(credit_qty, credit_unit)`` of an item whose pack is upgraded, when its credit is read
    again: ``found``, the value at the new rule's source; with none there, the quantity held
    (``qty`` in ``unit``) only when unit and source are as before and the value was not taken
    away."""
    assert of.rule is not None
    if found is not None:
        return checked_quantity(str(found)), of.rule.credit.unit
    held = qty if not taken_away and of.same_measure(unit) else None
    return held, of.rule.credit.unit


def local_no_refused(
    of: RuleOfItem,
    key: str,
    parent_key: str | None,
    old: str | None,
    new: str,
) -> bool:
    """Whether ``local_no`` may not become ``new``: the item's key is composed or allocated, so it
    must still read ``{parent.key}-{local_no}`` (Q16). With no adopted rules the key's own shape
    says whether it was made that way, and so it does for an item made from its parent's key when
    the version in force numbers the type otherwise."""
    if new == old:
        return False
    reads = old is not None and key == f"{parent_key}-{old}"
    if of.rule is None:
        return reads
    if not composes(of.rule):
        return reads and of.upgraded and (of.made is None or composes(of.made))
    return key != f"{parent_key}-{new}"


def item_changes(
    old: Mapping[str, Any],
    psets: Mapping[str, Any],
    of: RuleOfItem,
    *,
    revision: str | None,
    local_no: str | None = None,
    credit_qty: str | None = None,
    values: Mapping[str, Mapping[str, Any]] | None = None,
    key_status: str | None = None,
    pattern_code: str | None = None,
) -> tuple[dict[str, list[Any]], list[Value]]:
    """``({field: [before, after]}, changed property values)`` of a revise of an item whose typed
    fields are ``old``. A ``None`` argument (but for ``revision``) changes nothing. With no rule
    in ``of`` the credit cannot be derived, so a change of a value or of the credit is refused.
    Under an upgraded pack a change of the old source or the new one reads the credit again."""
    changed = [v for v in given_values(values) if value_at(psets, v.path) != v.value]
    given = {v.path: v.value for v in changed}
    qty, unit = old["credit_qty"], old["credit_unit"]
    rule = of.rule
    source = source_path(rule)
    if credit_qty is not None:
        qty, unit = credit_qty, unit if rule is None else rule.credit.unit
    elif rule is not None and not of.upgraded:
        if source is not None and source in given:
            found = given[source]
            qty = checked_quantity(None if found is None else str(found))
            unit = rule.credit.unit
    elif rule is not None and {source, source_path(of.made)} & given.keys():
        found = None if source is None else given.get(source, value_at(psets, source))
        qty, unit = measured_anew(of, found, qty, unit, taken_away=source in given)
    held = old["credit_qty"]
    if qty is not None and held is not None and Decimal(qty) == Decimal(held):
        qty = held  # quantities compare as numbers: ``6.0`` is no change to ``6``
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
    if rule is None and (changed or "credit_qty" in changes):
        raise KitRuleError(MSG_PACK_GONE)
    for v in changed:
        changes["psets." + ".".join(v.path)] = [value_at(psets, v.path), v.value]
    return changes, changed
