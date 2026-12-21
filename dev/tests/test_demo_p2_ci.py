"""P2-CI-T10: the demo skeleton `dev/demos/P2-CI.sh` runs clause scripts and prints one table.

Runs the skeleton against a fixture directory (TL_DEMO_DIR) holding a passing clause script,
a failing one and one with no PASS line. No network: the clause scripts only echo.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SKELETON = REPO / "dev" / "demos" / "P2-CI.sh"

PASSING = """#!/usr/bin/env bash
echo "ROW alpha | 1 | 2"
echo "ROW beta one | x | yy"
echo "PASS a-pass"
"""

FAILING = """#!/usr/bin/env bash
echo "boom"
exit 3
"""

NO_PASS = """#!/usr/bin/env bash
echo "ROW c | 0 | 1"
echo "nothing"
"""

EXPECTED_TABLE = """\
| clause          | before | after |
| a-pass alpha    | 1      | 2     |
| a-pass beta one | x      | yy    |
| FAIL b-fail     | -      | -     |
| c-nopass c      | 0      | 1     |
| FAIL c-nopass   | -      | -     |
FAIL b-fail (exit 3, last 3 output lines):
    boom
FAIL c-nopass (exit 0, last 3 output lines):
    ROW c | 0 | 1
    nothing
wall: Ns
DEMO: FAIL
"""


def run_skeleton(clause_dir: Path, only: str | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "TL_DEMO_ONLY"}
    env["TL_DEMO_DIR"] = str(clause_dir)
    if only is not None:
        env["TL_DEMO_ONLY"] = only
    return subprocess.run(
        ["bash", str(SKELETON)],
        capture_output=True,
        text=True,
        env=env,
        cwd=REPO,
        timeout=120,
    )


@pytest.fixture
def clause_dir(tmp_path: Path) -> Path:
    d = tmp_path / "p2_ci"
    d.mkdir()
    (d / "a-pass.sh").write_text(PASSING)
    (d / "b-fail.sh").write_text(FAILING)
    (d / "c-nopass.sh").write_text(NO_PASS)
    return d


def test_table_text_and_exit_code_pinned(clause_dir: Path) -> None:
    res = run_skeleton(clause_dir)
    assert res.returncode == 1
    out = re.sub(r"wall: \d+s", "wall: Ns", res.stdout)
    assert out == EXPECTED_TABLE


def test_passing_only_exits_zero(tmp_path: Path) -> None:
    d = tmp_path / "p2_ci"
    d.mkdir()
    (d / "a-pass.sh").write_text(PASSING)
    res = run_skeleton(d)
    assert res.returncode == 0
    assert res.stdout.splitlines()[-1] == "DEMO: PASS"
    assert "FAIL" not in res.stdout


def test_tl_demo_only_selects_units(clause_dir: Path) -> None:
    res = run_skeleton(clause_dir, only="a-pass")
    assert res.returncode == 0
    assert "b-fail" not in res.stdout
    assert "c-nopass" not in res.stdout
    assert res.stdout.splitlines()[-1] == "DEMO: PASS"


def test_no_clause_scripts_fails(tmp_path: Path) -> None:
    d = tmp_path / "empty"
    d.mkdir()
    res = run_skeleton(d)
    assert res.returncode == 1
    assert res.stdout.strip() == "DEMO: FAIL no clauses"
