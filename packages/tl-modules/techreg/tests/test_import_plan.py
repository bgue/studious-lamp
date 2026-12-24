"""The pure plan of a register file: each class and each row text (S6b, design 3.1, 3.3)."""

from __future__ import annotations

from typing import Any

import pytest
from tl_core.numbering.pattern import parse_pattern
from tl_mod_techreg.imports.mapping import (
    MappingError,
    RegisterMapping,
    parse_mapping,
    read_rows,
)
from tl_mod_techreg.imports.plan import Existing, Plan, plan_register_import
from tl_mod_techreg.rules import CreditRule, ItemTypeRule, NumberingRule

LINE = ItemTypeRule("piping.line", (), NumberingRule("external", pattern="line-number"))
ISO = ItemTypeRule("piping.iso", ("piping.line",), NumberingRule("external"))
SPOOL = ItemTypeRule("piping.spool", ("piping.iso",), NumberingRule("composed"))
WELD = ItemTypeRule(
    "piping.weld",
    ("piping.iso",),
    NumberingRule("composed", field="allocated"),
    required_psets=("weld",),
    credit=CreditRule("inch-dia", "psets.weld.size_in"),
)
RULES = {r.key: r for r in (LINE, ISO, SPOOL, WELD)}
PATTERNS = {"line-number": parse_pattern("L-{seq:3}")}
HEADERS = {
    "Type": "type",
    "Key": "key",
    "Local": "local_no",
    "Parent": "parent",
    "Rev": "revision",
    "Qty": "credit_qty",
    "Scope": "scope_item",
    "Size": "psets.weld.size_in",
}
MAPPING = parse_mapping(
    {
        "name": "t",
        "columns": [
            {"column": c, "to": to, **({"type": "decimal"} if c == "Size" else {})}
            for c, to in HEADERS.items()
        ],
    }
)


def cells(**given: str) -> dict[str, str | None]:
    return {name: given.get(name) for name in HEADERS}


def rows(*given: dict[str, str]) -> list[dict[str, Any]]:
    return [{"line": n, "cells": cells(**g)} for n, g in enumerate(given, 2)]


def have(key: str, item_type: str, parent: str | None = None, **more: Any) -> Existing:
    return Existing(
        id=f"id-{key}", key=key, item_type=item_type, rule=RULES[item_type], parent_key=parent,
        **more,
    )  # fmt: skip


def plan(
    *given: dict[str, str],
    existing: tuple[Existing, ...] = (),
    taken: tuple[str, ...] = (),
    scope_items: tuple[str, ...] = (),
    mapping: RegisterMapping = MAPPING,
) -> Plan:
    known = {e.key: e for e in existing}
    return plan_register_import(
        read_rows(rows(*given), mapping),
        RULES,
        known,
        {*taken, *known},
        scope_items,
        mapping=mapping,
        patterns=PATTERNS,
    )


def texts(found: Plan) -> dict[int, tuple[str, ...]]:
    return {r.line: r.problems for r in found.invalid}


def line(key: str, **more: str) -> dict[str, str]:
    return {"Type": LINE.key, "Key": key, **more}


def iso(key: str, parent: str = "L-001", **more: str) -> dict[str, str]:
    return {"Type": ISO.key, "Key": key, "Parent": parent, **more}


def weld(local: str, parent: str = "I-1", **more: str) -> dict[str, str]:
    return {"Type": WELD.key, "Local": local, "Parent": parent, "Size": "6", **more}


def test_new_rows_are_ordered_parents_first_with_composed_keys_and_the_pattern() -> None:
    found = plan(weld("W1"), iso("I-1"), line("L-001"), line("odd"))
    assert [r.key for r in found.new] == ["L-001", "I-1", "I-1-W1", "odd"]
    assert [(r.key_status, r.pattern_code) for r in found.new] == [
        ("ok", None),
        ("ok", None),
        ("ok", None),
        ("violation", "line-number"),
    ]
    assert found.new[2].values == {"weld": {"size_in": 6}} and found.invalid == ()
    assert found.counts() == {
        "new": 4, "changed": 0, "unchanged": 0, "removed": 0, "invalid": 0,
    }  # fmt: skip


def test_changed_unchanged_and_removed() -> None:
    psets = {"weld": {"size_in": 6}}
    mine = {"credit_qty": "6", "credit_unit": "inch-dia", "local_no": "W1", "psets": psets}
    existing = (
        have("L-001", LINE.key),
        have("I-1", ISO.key, "L-001", revision="A"),
        have("I-1-W1", WELD.key, "I-1", **mine),
        have("I-1-W9", WELD.key, "I-1"),
    )
    found = plan(
        iso("I-1", Rev="B"), weld("W1", Size="8", Rev="B"), existing=existing[:3]
    )  # fmt: skip
    assert [c.changes for c in found.changed] == [
        {"revision": ["A", "B"]},
        {"revision": [None, "B"], "credit_qty": ["6", "8"], "psets.weld.size_in": [6, 8]},
    ]
    same = plan(iso("I-1"), weld("W1"), existing=existing)
    assert same.unchanged == ("I-1", "I-1-W1") and same.changed == ()
    assert same.removed == ("I-1-W9",)  # the file's types only: the line is not listed
    # a changed row needs a design revision label, from the file or the item
    assert texts(plan(weld("W1", Size="8"), existing=existing)) == {2: ("Rev: blank",)}


@pytest.mark.parametrize(
    ("row", "text"),
    [
        ({"Type": LINE.key}, "Key: blank"),
        ({"Key": "x"}, "Type: blank"),
        ({"Type": "piping.nothing", "Key": "x"}, "Type: item type not found"),
        ({"Type": WELD.key, "Local": "1", "Size": "6"}, "Parent: blank"),
        ({"Type": WELD.key, "Parent": "I-1", "Size": "6"}, "Local: blank"),
        (weld("1", Size="six"), "Size: not a number"),
        ({**weld("1"), "Qty": "-1"}, "Qty: not a quantity"),
        (weld("1", Size="-1"), "Size: not a quantity"),
        (line("a@b"), "Key: a key may not hold '@'"),
        (line("x" * 65), "Key: too long"),
        (line("a\x00"), "Key: holds a control character"),
        ({"Type": WELD.key, "Local": "1", "Parent": "I-1"}, "Size: blank"),
        (weld("1", parent="NOPE"), "parent not found"),
        (weld("1", parent="L-001"), "parent type not allowed"),
        (line("x", Parent="L-001"), "parent type not allowed"),
        (weld("1", Scope="NOPE"), "scope item not found"),
        ({**weld("1"), "Key": "I-1-2"}, "Key: the key does not match its parent and local number"),
        (line("TAKEN"), "key not available"),
        (iso("L-001"), "key not available"),  # held by an item of another type
    ],
)
def test_each_invalid_row_has_its_fixed_text_and_no_cell(row: dict[str, str], text: str) -> None:
    existing = (have("L-001", LINE.key), have("I-1", ISO.key, "L-001"))
    found = plan(row, existing=existing, taken=("TAKEN",))
    assert texts(found) == {2: (text,)} and found.new == () and found.changed == ()


def test_a_parent_that_is_not_found_is_asked_nothing_else() -> None:
    found = plan(weld("1", parent="NOPE", Scope="NOPE"), taken=("NOPE-1",))
    assert texts(found) == {2: ("parent not found",)}


def test_a_repeated_key_refuses_both_rows_and_their_children() -> None:
    found = plan(
        iso("I-2"), iso("I-2"), weld("1", parent="I-2"), existing=(have("L-001", LINE.key),)
    )
    assert texts(found) == {
        2: ("key repeated in file",),
        3: ("key repeated in file",),
        4: ("parent not found",),
    }


def test_an_existing_item_keeps_its_parent_and_local_number() -> None:
    existing = (have("I-1", ISO.key, "L-001"), have("I-1-W1", WELD.key, "I-1", local_no="W1"))
    moved = {"Type": WELD.key, "Key": "I-1-W1", "Parent": "I-2"}
    assert texts(plan(moved, existing=existing)) == {2: ("parent cannot change",)}
    renumbered = {"Type": WELD.key, "Key": "I-1-W1", "Local": "W2"}
    assert texts(plan(renumbered, existing=existing)) == {
        2: ("Local: the key does not match its parent and local number",)
    }


def test_a_scope_item_counts_for_new_rows_only() -> None:
    existing = (have("I-1", ISO.key, "L-001"),)
    found = plan(iso("I-1", Scope="NOPE"), existing=existing)
    assert found.unchanged == ("I-1",)
    assert (
        plan(weld("1", Scope="S"), existing=existing, scope_items=("S",)).new[0].scope_item == "S"
    )


def test_a_cell_that_starts_like_a_formula_stays_text() -> None:
    found = plan(line('=1+1"'))
    assert [r.key for r in found.new] == ['=1+1"']


@pytest.mark.parametrize(
    "bad", ["\u202e", "\u009b", "\u2028", "\u200f", "\ud800", "\n", "\r", "\t"]
)
@pytest.mark.parametrize("column", ["Size", "Rev", "Key"])
def test_no_cell_keeps_a_control_or_direction_character(bad: str, column: str) -> None:
    existing = (have("I-1", ISO.key, "L-001"), have("I-1-W1", WELD.key, "I-1", local_no="W1"))
    for local in ("W1", "W2"):  # a changed row and a new one
        found = plan(weld(local, **{column: f"1{bad}2"}), existing=existing)
        assert texts(found) == {2: (f"{column}: holds a control character",)}
        assert found.new == () and found.changed == ()


def test_quantities_compare_as_numbers() -> None:
    mine = {"credit_qty": "6", "credit_unit": "inch-dia", "local_no": "W1", "revision": "A"}
    existing = (have("I-1-W1", WELD.key, "I-1", psets={"weld": {"size_in": 6}}, **mine),)
    for same in ("6", "6.0", "06.000"):
        found = plan(weld("W1", Qty=same), existing=existing)
        assert found.unchanged == ("I-1-W1",) and found.changed == ()
    assert plan(weld("W1", Qty="6.5"), existing=existing).changed[0].changes == {
        "credit_qty": ["6", "6.5"]
    }


def test_the_digest_follows_the_plan() -> None:
    assert plan(line("a")).digest() == plan(line("a")).digest() != plan(line("b")).digest()


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "x", "item_type": "a.b", "columns": [{"column": "K", "to": "key"}], "extra": 1},
        {"name": "x", "columns": [{"column": "K", "to": "key"}]},
        {"name": "x", "item_type": "a.b", "columns": [{"column": "K", "to": "class"}]},
        {"name": "x", "item_type": "a.b", "columns": [{"column": "K", "to": "key", "x": 1}]},
        {
            "name": "x",
            "item_type": "a.b",
            "columns": [{"column": "K", "to": "key"}, {"column": "K", "to": "parent"}],
        },
    ],
)
def test_a_map_with_an_unknown_key_or_field_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(MappingError, match="^the column map is not usable"):
        parse_mapping(bad)


def test_a_file_without_a_mapped_column_is_refused() -> None:
    with pytest.raises(MappingError, match=r"^the file lacks the column\(s\): Type"):
        read_rows([{"line": 2, "cells": {"Key": "a"}}], MAPPING)
