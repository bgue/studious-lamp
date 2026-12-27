"""The P2-RT1 demo script's text (P2-RT1-T5b).

No test runs the demo; the driver comes in T5c. The script is read, not run. It must be
executable, start with ``set -euo pipefail`` after its header comment, name the eight driver
calls of the clause table, default ``CLAUSES`` to all eight and ``TL_DEMO_BACKENDS`` to
``sqlite postgres``, and pass ``bash -n``.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "dev" / "demos" / "P2-RT1.sh"

DRIVER_CALLS = (
    "p2_rt1_demo.py publish",
    "p2_rt1_demo.py create",
    "p2_rt1_demo.py offer",
    "p2_rt1_demo.py record",
    "p2_rt1_demo.py hold",
    "p2_rt1_demo.py confirm",
    "p2_rt1_demo.py credit",
    "p2_rt1_demo.py hidden",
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


def test_the_script_names_the_eight_driver_calls_of_the_clause_table() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    for call in DRIVER_CALLS:
        assert call in text, call


def test_clauses_default_to_all_eight() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert 'CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8}"' in text


def test_backends_default_to_sqlite_and_postgres() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert 'BACKENDS="${TL_DEMO_BACKENDS:-sqlite postgres}"' in text
    assert "for backend in $BACKENDS;" in text


def test_a_blank_backend_list_is_refused() -> None:
    """Without the check the loop runs zero times and the script reports success."""
    text = SCRIPT.read_text(encoding="utf-8")
    assert '[ -n "${BACKENDS// /}" ] || {' in text


def test_the_script_passes_bash_syntax_check() -> None:
    subprocess.run(["bash", "-n", str(SCRIPT)], check=True)
