"""The P2-MOD3 demo script's text (P2-MOD3-T7a).

No test runs the demo; the drivers come in other tickets. The script is read, not run. It must be
executable, start with ``set -euo pipefail`` after its header comment, name the nine driver calls of
the clause table, and default ``CLAUSES`` to all nine.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "dev" / "demos" / "P2-MOD3.sh"

DRIVER_CALLS = (
    "p2_mod3_demo.py labor",
    "p2_mod3_demo.py others",
    "p2_mod3_demo.py refuse",
    "p2_mod3_demo.py prefill",
    "p2_mod3_views.py agent",
    "p2_mod3_views.py snapshot",
    "p2_mod3_demo.py late",
    "p2_mod3_views.py attach",
    "p2_mod3_views.py nav",
)


def test_the_script_is_executable() -> None:
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK)
    assert SCRIPT.stat().st_mode & 0o777 == 0o755


def test_the_script_starts_with_strict_mode_after_the_header_comment() -> None:
    lines = [line for line in SCRIPT.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines[0].startswith("#!/usr/bin/env bash")
    code = [line for line in lines[1:] if not line.lstrip().startswith("#")]
    assert code[0] == "set -euo pipefail"
    assert all(line.startswith("#") for line in lines[1 : lines.index("set -euo pipefail")])


def test_the_script_names_the_nine_driver_calls_of_the_clause_table() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    for call in DRIVER_CALLS:
        assert call in text, call


def test_clauses_default_to_all_nine() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert 'CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9}"' in text
