"""One order for each set of ``Literal`` values in ``packages/*/src`` (P2-CI-AO1).

``typing`` caches ``Literal[...] | None``, and two literals with the same values in another order
are equal to it: the one built first wins. So the order in the committed OpenAPI document would
depend on the import order.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from pathlib import Path

PACKAGES = Path(__file__).resolve().parents[2] / "packages"

_VIEWERS = "the model and drawing viewers are not touched"
_ACCESS = "types a command spec field, which the API document does not describe"

#: Files that may spell a set in another order than the rest, with the reason.
ALLOWED: dict[tuple[str, tuple[str, ...]], str] = {
    ("tl-modules/models/src/tl_mod_models/tools.py", ("drawing", "model")): _VIEWERS,
    ("tl-tui/src/tl_tui/trace_text.py", ("both", "out", "in")): (
        "the order the TUI cycles through; the TUI is not in the API document"
    ),
    **{
        (f"tl-modules/{m}/src/tl_mod_{m}/commands.py", ("admin", "controller", "user")): _ACCESS
        for m in ("correspondence", "cost", "documents", "schedule", "schemareg")
    },
}


def _literals() -> list[tuple[str, tuple[object, ...]]]:
    """``(file, values)`` of every ``Literal[...]`` with constant values."""
    found: list[tuple[str, tuple[object, ...]]] = []
    for path in sorted(PACKAGES.rglob("*.py")):
        relative = path.relative_to(PACKAGES)
        if "src" not in relative.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Subscript):
                continue
            head = node.value
            name = head.attr if isinstance(head, ast.Attribute) else getattr(head, "id", None)
            if name != "Literal":
                continue
            inner = node.slice
            items = inner.elts if isinstance(inner, ast.Tuple) else [inner]
            values = tuple(i.value for i in items if isinstance(i, ast.Constant))
            if len(values) == len(items):
                found.append((relative.as_posix(), values))
    return found


def test_each_set_of_literal_values_has_one_order() -> None:
    orders: defaultdict[frozenset[object], defaultdict[tuple[object, ...], set[str]]]
    orders = defaultdict(lambda: defaultdict(set))
    for file, values in _literals():
        if (file, values) not in ALLOWED:
            orders[frozenset(values)][values].add(file)
    mixed = [dict(found) for found in orders.values() if len(found) > 1]
    assert mixed == [], "spell each set of Literal values in one order"


def test_every_allowed_exception_still_exists() -> None:
    assert set(ALLOWED) <= set(_literals())
