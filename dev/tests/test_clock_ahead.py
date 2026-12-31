"""``dev/clock_ahead.sh`` refuses bad arguments and a machine without ``faketime`` in one line."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "clock_ahead.sh"


def refused(tmp_path: Path, *args: str) -> str:
    """One run with an empty ``PATH``: exit 2, nothing on stdout, one line on stderr."""
    bash = shutil.which("bash")
    assert bash is not None
    done = subprocess.run(
        [bash, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        env={"PATH": str(tmp_path)},
        check=False,
    )
    assert (done.returncode, done.stdout) == (2, ""), done
    assert len(done.stderr.splitlines()) == 1, done.stderr
    return done.stderr


@pytest.mark.parametrize("args", [(), ("",), ("soon",), ("-5",), ("1.5",), ("packages",)])
def test_the_first_argument_is_a_whole_number_of_days(
    tmp_path: Path, args: tuple[str, ...]
) -> None:
    assert "usage: dev/clock_ahead.sh DAYS [PATHS]" in refused(tmp_path, *args)


def test_without_faketime_it_says_so(tmp_path: Path) -> None:
    assert "faketime is not installed" in refused(tmp_path, "60")
