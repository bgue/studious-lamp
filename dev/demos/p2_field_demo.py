"""Driver dispatcher for the P2-FIELD demo (`dev/demos/P2-FIELD.sh`).

Usage: ``uv run python dev/demos/p2_field_demo.py <name>`` where ``<name>`` is one of the ten clause
names, or ``--list`` (first argument only) to print the names in order.

The clause code lives in three modules next to this file, written by later tickets:
``p2_field_demo_a`` (bind, notice, stop: T12), ``p2_field_demo_b`` (halt, thread, relay: T13)
and ``p2_field_demo_c`` (hidden, quiet, caps, feed: T14). Each exposes
``CLAUSES: dict[str, Callable[[], str]]``; a callable prints its ``ok`` lines and returns the
RESULT text, raising ``AssertionError`` on a miss.

Until a module exists, its clauses print ``RED <name>: driver module <module> is not written
yet`` on stderr and exit 1. Standard library only; no import from ``tl_*``.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Callable
from typing import Any

CLAUSE_NAMES: tuple[str, ...] = (
    "bind",
    "notice",
    "stop",
    "halt",
    "thread",
    "relay",
    "hidden",
    "quiet",
    "caps",
    "feed",
)

CLAUSE_MODULES: dict[str, str] = {
    "bind": "p2_field_demo_a",
    "notice": "p2_field_demo_a",
    "stop": "p2_field_demo_a",
    "halt": "p2_field_demo_b",
    "thread": "p2_field_demo_b",
    "relay": "p2_field_demo_b",
    "hidden": "p2_field_demo_c",
    "quiet": "p2_field_demo_c",
    "caps": "p2_field_demo_c",
    "feed": "p2_field_demo_c",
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
