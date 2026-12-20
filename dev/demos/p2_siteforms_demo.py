"""Driver dispatcher for the P2-SITEFORMS demo (`dev/demos/P2-SITEFORMS.sh`).

Usage: ``uv run python dev/demos/p2_siteforms_demo.py <name>`` where ``<name>`` is one of the
ten clause names, or ``--list`` (first argument only) to print the names in order.

The clause code lives in one module per clause, next to this file, written by the units that
turn each clause green: ``p2_siteforms_c01_define`` ... ``p2_siteforms_c10_cost``. Each exposes
``CLAUSES: dict[str, Callable[[], str]]``; a callable prints its ``ok`` lines and returns the
RESULT text, raising ``AssertionError`` on a miss.

Until a module exists, its clause prints ``RED <name>: driver module <module> is not written
yet`` on stderr and exits 1. Standard library only; no import from ``tl_*``.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Callable
from typing import Any

CLAUSE_NAMES: tuple[str, ...] = (
    "define",
    "kinds",
    "distribute",
    "lookup",
    "permit",
    "confirm",
    "stop",
    "hidden",
    "webonly",
    "cost",
)

CLAUSE_MODULES: dict[str, str] = {
    "define": "p2_siteforms_c01_define",
    "kinds": "p2_siteforms_c02_kinds",
    "distribute": "p2_siteforms_c03_distribute",
    "lookup": "p2_siteforms_c04_lookup",
    "permit": "p2_siteforms_c05_permit",
    "confirm": "p2_siteforms_c06_confirm",
    "stop": "p2_siteforms_c07_stop",
    "hidden": "p2_siteforms_c08_hidden",
    "webonly": "p2_siteforms_c09_webonly",
    "cost": "p2_siteforms_c10_cost",
}


def run(name: str, import_module: Callable[[str], Any] = importlib.import_module) -> int:
    """0 on pass; 1 with `RED <name>: driver module <module> is not written yet` on stderr when the
    module is missing (ModuleNotFoundError whose .name is that module), or on AssertionError."""
    if name not in CLAUSE_MODULES:
        print(f"unknown clause: {name}", file=sys.stderr)
        return 2
    module_name = CLAUSE_MODULES[name]
    try:
        module = import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name != module_name:
            raise
        print(
            f"RED {name}: driver module {module_name} is not written yet",
            file=sys.stderr,
        )
        return 1
    try:
        result = module.CLAUSES[name]()
    except AssertionError as exc:
        print(f"MISS {name}: {exc}", file=sys.stderr)
        return 1
    print(f"RESULT {result}")
    return 0


def main(argv: list[str]) -> int:
    if argv == ["--list"]:
        for name in CLAUSE_NAMES:
            print(name)
        return 0
    if len(argv) != 1 or argv[0] not in CLAUSE_MODULES:
        print(f"unknown clause: {' '.join(argv)}", file=sys.stderr)
        return 2
    return run(argv[0])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
