"""Driver for dev/demos/P2-REQ1.sh: the ten clauses of docs/tickets/P2-REQ1/README.md "Demo".

One mode per clause. A clause that is built is a function in ``CLAUSES``: it prints ``ok <what>``
lines and returns the text of its ``RESULT`` line. A clause with no function there is not built: it
prints ``FAIL`` with its number and exits 1. The unit that builds a clause adds its function (and
the set-up it needs to the shell script); the model is ``p2_rt1_demo.py``.
"""

from __future__ import annotations

import sys
from collections.abc import Callable

#: mode -> (clause number, what the clause shows), in the plan's order
MODES: dict[str, tuple[int, str]] = {
    "fifo": (1, "stock is issued first in, first out, and the requisition shows both picks"),
    "partial": (2, "a partial fulfil and two lines of one item claim no stock twice"),
    "reservations": (3, "own-package reservations are issued first, another IWP's never"),
    "units": (4, "a wrong unit and a missing cost code are refused; no price anywhere"),
    "purchase": (5, "a shortage is a start constraint naming a purchase need, and it refreshes"),
    "poline": (6, "a shortage targets a PO line; the waive and the clear let the work start"),
    "readiness": (7, "the IWP is not ready until its requisition is met"),
    "hidden": (8, "a requisition for a restricted IWP answers as missing on every surface"),
    "access": (9, "both access words, no agent, and no cancel after an issue"),
    "rebuild": (10, "a rebuild agrees, and API, CLI and TUI show the same fulfilment lines"),
}
CLAUSES: dict[str, Callable[[], str]] = {}


def main(argv: list[str]) -> int:
    mode = argv[0] if len(argv) == 1 else ""
    if mode not in MODES:
        print(f"usage: p2_req1_demo.py {{{'|'.join(MODES)}}}", file=sys.stderr)
        return 2
    number, title = MODES[mode]
    built = CLAUSES.get(mode)
    if built is None:
        print(f"FAIL clause {number}: not built: {title}")
        return 1
    print(f"RESULT {built()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
