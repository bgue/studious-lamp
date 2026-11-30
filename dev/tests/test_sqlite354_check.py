"""P2-TOOLS-CF1: the local check that runs the confidentiality walks on SQLite 3.54 exists and
names the interpreter that ships it (the run itself needs uv to fetch CPython 3.12.16)."""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def test_the_sqlite_354_check_runs_the_walks_on_the_newer_interpreter() -> None:
    script = (REPO / "dev" / "sqlite354.sh").read_text()
    assert "--python 3.12.16" in script  # the CPython that ships SQLite 3.54.1
    assert "(3, 54)" in script  # it refuses to run on an older SQLite
    for path in ("tests/confidentiality", "test_web_TW1.py", "test_api_insp.py"):
        assert path in script
    assert "sqlite354 *args:" in (REPO / "justfile").read_text()
