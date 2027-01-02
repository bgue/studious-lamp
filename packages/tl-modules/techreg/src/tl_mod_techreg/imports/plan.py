"""The plan of a register file (design 3.1, 3.3): pure, no database.

``existing`` holds the Active items the viewer may read, ``taken_keys`` every record key of the
project (a key in it that is not such an item of the row's type answers ``key not available`` and
nothing more), ``scope_items`` the keys of the scope items the viewer may read. A new or changed row
also carries what it writes that does not conform (``warnings``). A row whose parent
is not found is asked nothing else, so it reads the same whether the parent is hidden or absent.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from pydantic import ValidationError
from tl_core.kit.errors import KitRuleError
from tl_core.numbering.pattern import Pattern
from tl_core.services.errors import PsetValidationError
from tl_core.services.records import RESERVED_KEY_CHARS
from tl_core.text import MSG_RECORD_ID, record_ids_in
from tl_mod_awp.progress.sources import MSG_TAKEN
from tl_schema.effective import EffectiveSchema

from tl_mod_techreg.commands import CreateItem
from tl_mod_techreg.errors import (
    MSG_ITEM_TYPE,
    MSG_KEY,
    MSG_KEY_ALLOCATED,
    MSG_KEY_COMPOSED,
    MSG_KEY_REPEATED,
    MSG_KEY_RESERVED,
    MSG_PARENT,
    MSG_PARENT_FIXED,
    MSG_PARENT_TYPE,
    MSG_SCOPE_ITEM,
)
from tl_mod_techreg.imports.mapping import ImportRow, RegisterMapping
from tl_mod_techreg.rules import ItemTypeRule, RuleOfItem
from tl_mod_techreg.values import (
    Value,
    checked_quantity,
    composes,
    item_changes,
    local_no_refused,
    marked_values,
    refused_values,
    source_path,
    value_at,
)


@dataclass(frozen=True)
class Existing:
    """One Active item the viewer may read, with the rules of its own pack."""

    id: str
    key: str
    item_type: str
    rule: ItemTypeRule | None
    parent_key: str | None = None
    local_no: str | None = None
    revision: str | None = None
    credit_qty: str | None = None
    credit_unit: str | None = None
    psets: Mapping[str, Any] = field(default_factory=dict[str, Any])
    upgraded: bool = False  # ``rule`` is of another version than the item's
    made: ItemTypeRule | None = None  # the rule of its own version, when upgraded

    @property
    def of(self) -> RuleOfItem:
        return RuleOfItem(self.rule, self.upgraded, self.made)


@dataclass(frozen=True)
class NewRow:
    line: int
    key: str
    item_type: str
    parent_key: str | None
    local_no: str | None
    revision: str | None
    credit_qty: str | None
    scope_item: str | None
    values: dict[str, dict[str, Any]]
    key_status: str = "ok"
    pattern_code: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChangedRow:
    line: int
    key: str
    item_id: str
    revision: str
    local_no: str | None
    credit_qty: str | None
    values: dict[str, dict[str, Any]]
    changes: dict[str, list[Any]]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class InvalidRow:
    line: int
    problems: tuple[str, ...]


@dataclass(frozen=True)
class Plan:
    """``new`` is in an order in which a parent stands before its children."""

    new: tuple[NewRow, ...] = ()
    changed: tuple[ChangedRow, ...] = ()
    unchanged: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    invalid: tuple[InvalidRow, ...] = ()
    #: The pack and the map's text the plan was made with: in the digest, in no count.
    basis: str = ""

    def counts(self) -> dict[str, int]:
        return {name: len(getattr(self, name)) for name in asdict(self) if name != "basis"}

    def nonconforming(self) -> list[NewRow | ChangedRow]:
        """The new and changed rows that have a warning, in the file's order."""
        return sorted((r for r in (*self.new, *self.changed) if r.warnings), key=lambda r: r.line)

    def digest(self) -> str:
        text = json.dumps(asdict(self), sort_keys=True, default=str)
        return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _keyed(
    row: ImportRow, rule: ItemTypeRule | None, existing: Mapping[str, Existing]
) -> ImportRow:
    """``row`` with its composed key when the file gives none. With no rule for the type (the
    version in force dropped it), only the key of an item of that type is composed; so too when
    the version in force no longer composes the type and the item was made so."""
    if row.key is not None or row.parent is None or row.local_no is None:
        return row
    key = f"{row.parent}-{row.local_no}"
    if rule is None or rule.numbering.rule != "composed":
        found = existing.get(key)
        if found is None or found.item_type != row.item_type:
            return row
        if rule is not None and (found.made is None or not composes(found.made)):
            return row
    return replace(row, key=key)


def plan_register_import(
    rows: Sequence[ImportRow],
    rules: Mapping[str, ItemTypeRule],
    existing: Mapping[str, Existing],
    taken_keys: Collection[str],
    scope_items: Collection[str],
    *,
    mapping: RegisterMapping,
    patterns: Mapping[str, Pattern] | None = None,
    schema: EffectiveSchema | None = None,
    taken: Callable[[str, str], bool] | None = None,
) -> Plan:
    """``taken(scope item key, item type)``: an item of the type may not join the scope item. A new
    row is refused too when an earlier new row of another type joins the same one."""
    keyed = [_keyed(row, rules.get(row.item_type), existing) for row in rows]
    repeated = {k for k, n in Counter(r.key for r in keyed if r.key).items() if n > 1}
    in_file = {r.key: i for i, r in enumerate(keyed) if r.key and r.key not in repeated}
    new: dict[str, NewRow] = {}
    changed: list[ChangedRow] = []
    unchanged: list[str] = []
    invalid: dict[int, tuple[str, ...]] = {}
    done: set[int] = set()
    joined: dict[str, str] = {}  # scope item key -> the type of the file's new rows in it

    def plan_row(row: ImportRow) -> NewRow | ChangedRow | str | tuple[str, ...]:
        """A new or changed row, the key of an unchanged one, or the problems of an invalid one."""
        if row.problems:
            return row.problems
        rule = rules.get(row.item_type)
        key = row.key
        item = None if key is None else existing.get(key)
        if item is not None and item.item_type != row.item_type:
            item = None
        if rule is None and item is None:
            return (f"{mapping.header('type')}: {MSG_ITEM_TYPE}",)
        if key is None:
            assert rule is not None
            composed = rule.numbering.rule == "composed"
            missing = "key"
            if composed:
                missing = "parent" if row.parent is None else "local_no"
            return (f"{mapping.header(missing)}: blank",)
        if key in repeated:
            return (MSG_KEY_REPEATED,)
        if item is not None:
            kept = _existing_row(row, item, mapping, schema)
            if isinstance(kept, ChangedRow):  # new text only: what the row changes
                held = {"revision": item.revision, "local_no": item.local_no}
                held |= _columns(item.psets)
                given = {"revision": kept.revision, "local_no": kept.local_no}
                given |= _columns(kept.values)
                new_text = {n: v for n, v in given.items() if held.get(n) != v}
                if said := _id_problems(new_text, mapping):
                    return said
            return kept
        assert rule is not None
        parent_type: str | None = None
        if row.parent is not None:
            found = existing.get(row.parent)
            made = new.get(row.parent)
            if found is None and made is None:
                return (MSG_PARENT,)
            parent_type = found.item_type if found is not None else made.item_type  # type: ignore[union-attr]
            if parent_type not in rule.parents:
                return (MSG_PARENT_TYPE,)
        elif rule.parents:
            return (f"{mapping.header('parent')}: blank",)
        if key in taken_keys:
            return (MSG_KEY,)
        made = _new_row(row, key, rule, scope_items, mapping, patterns or {}, schema)
        if isinstance(made, NewRow):
            text = {"key": made.key, "local_no": made.local_no, "revision": made.revision}
            if said := _id_problems(text | _columns(made.values), mapping):
                return said
        if isinstance(made, NewRow) and made.scope_item is not None:
            refused = taken is not None and taken(made.scope_item, made.item_type)
            if refused or joined.setdefault(made.scope_item, made.item_type) != made.item_type:
                return (MSG_TAKEN,)
        return made

    def keep(
        index: int, row: ImportRow, found: NewRow | ChangedRow | str | tuple[str, ...]
    ) -> None:
        done.add(index)
        if isinstance(found, NewRow):
            new[found.key] = found
        elif isinstance(found, ChangedRow):
            changed.append(found)
        elif isinstance(found, str):
            unchanged.append(found)
        else:
            invalid[row.line] = found

    for start in range(len(keyed)):
        stack = [start]
        waiting: set[int] = set()
        while stack:  # parents from the file first; a loop of parents resolves none of them
            index = stack[-1]
            if index in done:
                stack.pop()
                continue
            row = keyed[index]
            above = None if row.parent in existing else in_file.get(row.parent or "")
            if above is not None and above not in done and above not in waiting:
                waiting.add(index)
                stack.append(above)
                continue
            keep(index, row, plan_row(row))
            stack.pop()

    types = {r.item_type for r in keyed}
    in_keys = {r.key for r in keyed}
    return Plan(
        new=tuple(new.values()),
        changed=tuple(sorted(changed, key=lambda c: c.line)),
        unchanged=tuple(sorted(unchanged)),
        removed=tuple(
            sorted(k for k, i in existing.items() if i.item_type in types and k not in in_keys)
        ),
        invalid=tuple(InvalidRow(line, invalid[line]) for line in sorted(invalid)),
    )


def _columns(psets: Mapping[str, Any]) -> dict[str, Any]:
    """``psets.<pset>.<name>`` (the column a mapping names) to its value."""
    return {
        f"psets.{pset}.{name}": value
        for pset, props in psets.items()
        for name, value in props.items()
    }


def _id_problems(written: Mapping[str, Any], mapping: RegisterMapping) -> tuple[str, ...]:
    """The columns of a row whose text holds a record id: applying the row would be refused."""
    return tuple(
        f"{mapping.header(name)}: {MSG_RECORD_ID}"
        for name, value in written.items()
        if value is not None and record_ids_in(json.dumps(value))
    )


def _value_problems(
    schema: EffectiveSchema | None, values: Sequence[Value], mapping: RegisterMapping
) -> tuple[str, ...]:
    if schema is None:
        return ()
    return tuple(
        f"{mapping.header('.'.join(('psets', *path)))}: {reason}"
        for path, reason in refused_values(schema, values)
    )


#: The longest value a warning shows.
WRITTEN_MAX = 80


def _warnings(
    schema: EffectiveSchema | None, values: Sequence[Value], mapping: RegisterMapping
) -> tuple[str, ...]:
    if schema is None:
        return ()
    return tuple(
        f"{mapping.header('.'.join(('psets', *v.path)))}: {_written(v.value)} {reason}"
        for v, reason in marked_values(schema, values)
    )


def _written(value: Any) -> str:
    """The value as the file has it, cut short: a cell may hold 10,000 characters."""
    said = value if isinstance(value, str) else json.dumps(value)
    return said if len(said) <= WRITTEN_MAX else f"{said[: WRITTEN_MAX - 3]}..."


def _model_problems(row: ImportRow, key: str, mapping: RegisterMapping) -> tuple[str, ...]:
    """What ``CreateItem``'s own model, and the reserved characters of a key, refuse of a new row.
    The key of a row with a local number may be composed from it, so that column is named."""
    key_column = mapping.header("key" if row.local_no is None else "local_no")
    if RESERVED_KEY_CHARS & set(key):
        return (f"{key_column}: {MSG_KEY_RESERVED}",)
    try:
        CreateItem(
            actor="user:plan",
            source="plan",
            scope="project:plan",
            item_type=row.item_type,
            pack="plan@0",
            key=key,
            local_no=row.local_no,
            revision=row.revision,
            values=row.values,
            credit_qty=row.credit_qty,
        )
    except ValidationError as exc:
        found: list[str] = []
        for error in exc.errors():
            name = str(error["loc"][0])
            column = key_column if name == "key" else mapping.header(name)
            reason = "too long" if error["type"].endswith("too_long") else "not allowed"
            found.append(f"{column}: {reason}")
        return tuple(found)
    return ()


def _existing_row(
    row: ImportRow, item: Existing, mapping: RegisterMapping, schema: EffectiveSchema | None
) -> ChangedRow | str | tuple[str, ...]:
    if row.parent is not None and row.parent != item.parent_key:
        return (MSG_PARENT_FIXED,)
    if row.local_no is not None and local_no_refused(
        item.of, item.key, item.parent_key, item.local_no, row.local_no
    ):
        return (f"{mapping.header('local_no')}: {MSG_KEY_COMPOSED}",)
    revision = row.revision or item.revision
    try:
        changes, changed = item_changes(
            asdict(replace(item, rule=None, made=None, psets={})),
            item.psets,
            item.of,
            revision=revision,
            local_no=row.local_no,
            credit_qty=row.credit_qty,
            values=row.values,
        )
    except PsetValidationError:
        return (_quantity_problem(item.rule, mapping),)
    except KitRuleError as exc:  # no rule of the item's pack: a fixed text
        return (str(exc),)
    if not changes:
        return item.key
    refused = _value_problems(schema, changed, mapping)
    if refused:
        return refused
    if revision is None:  # Item.Revised carries the design revision label
        return (f"{mapping.header('revision')}: blank",)
    return ChangedRow(
        row.line,
        item.key,
        item.id,
        revision,
        row.local_no,
        row.credit_qty,
        row.values,
        changes,
        _warnings(schema, changed, mapping),
    )


def _quantity_problem(rule: ItemTypeRule | None, mapping: RegisterMapping) -> str:
    path = source_path(rule) or ()
    return f"{mapping.header('.'.join(('psets', *path)))}: not a quantity"


def _new_row(
    row: ImportRow,
    key: str,
    rule: ItemTypeRule,
    scope_items: Collection[str],
    mapping: RegisterMapping,
    patterns: Mapping[str, Pattern],
    schema: EffectiveSchema | None,
) -> NewRow | tuple[str, ...]:
    kind = rule.numbering.rule
    if kind == "allocated":
        return (f"{mapping.header('key')}: {MSG_KEY_ALLOCATED}",)
    if kind == "composed" and row.local_no is not None and key != f"{row.parent}-{row.local_no}":
        return (f"{mapping.header('key')}: {MSG_KEY_COMPOSED}",)
    if kind == "composed" and row.parent is None:
        return (f"{mapping.header('parent')}: blank",)
    refused = _model_problems(row, key, mapping)
    if refused:
        return refused
    missing = tuple(
        f"{mapping.pset_header(n)}: blank" for n in rule.required_psets if n not in row.values
    )
    if missing:
        return missing
    given = [
        Value((pset, name), pset, "standard", name, value)
        for pset, props in sorted(row.values.items())
        for name, value in sorted(props.items())
    ]
    refused = _value_problems(schema, given, mapping)
    if refused:
        return refused
    path = source_path(rule)
    if row.credit_qty is None and path is not None:
        found = value_at(row.values, path)
        try:
            checked_quantity(None if found is None else str(found))
        except PsetValidationError:
            return (_quantity_problem(rule, mapping),)
    if row.scope_item is not None and row.scope_item not in scope_items:
        return (MSG_SCOPE_ITEM,)
    code = rule.numbering.pattern
    pattern = None if code is None else patterns.get(code)
    broken = pattern is not None and pattern.parse(key) is None
    return NewRow(
        row.line,
        key,
        row.item_type,
        row.parent,
        row.local_no,
        row.revision,
        row.credit_qty,
        row.scope_item,
        row.values,
        "violation" if broken else "ok",
        code if broken else None,
        _warnings(schema, given, mapping),
    )
