"""Headroom of the per-row hidden-record statement under its cap (P2-PROCESS-V3-S1).

    uv run python dev/tools/hidden_sql_headroom.py [--warn-below N]

Builds the statement for the four viewer cases of `packages/tl-core/tests/test_hidden_sql_size.py`
(account `''` and `user:treyes`, level 0 and 1), reads the cap from that test (`STATEMENT_CAP`,
never copied here) and prints one line and, below the warn limit (default 2500 bytes), a WARN
line. It reads the cap and the builder; it changes neither, and a WARN never changes the exit code.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TEST = REPO / "packages" / "tl-core" / "tests" / "test_hidden_sql_size.py"
WARN_BELOW = 2500
CASES = tuple((account, level) for account in ("", "user:treyes") for level in (0, 1))


def cap_of_test(path: Path = TEST) -> int:
    """`STATEMENT_CAP` as the test file declares it (the module is imported, not parsed)."""
    spec = importlib.util.spec_from_file_location("_hidden_sql_size_for_headroom", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cap = module.STATEMENT_CAP
    if not isinstance(cap, int) or isinstance(cap, bool):
        raise TypeError("STATEMENT_CAP is not an integer")
    return cap


def sizes() -> dict[tuple[str, int], int]:
    """Bytes of the per-row statement for each viewer case (the same call the test makes)."""
    from tl_core import confidentiality as cf

    out: dict[tuple[str, int], int] = {}
    for account, level in CASES:
        viewer = cf.Viewer(actor=account or "agent:x", level=level, account=account)
        sql = cf.hidden_sql(viewer, only="hr.id = l.id")
        if sql is None:
            raise RuntimeError(f"no statement for {account!r} level {level}")
        out[(account, level)] = len(sql)
    return out


def report(
    cap: int, measured: dict[tuple[str, int], int], warn_below: int = WARN_BELOW
) -> list[str]:
    """The lines to print: the headroom, then a WARN line when it is under the limit."""
    largest = max(measured.values())
    headroom = cap - largest
    lines = [f"hidden-sql headroom: {headroom} bytes (cap {cap}, largest statement {largest})"]
    if headroom < warn_below:
        lines.append(f"WARN headroom {headroom} < {warn_below}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warn-below", type=int, default=WARN_BELOW)
    args = parser.parse_args(argv)
    for line in report(cap_of_test(), sizes(), args.warn_below):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
