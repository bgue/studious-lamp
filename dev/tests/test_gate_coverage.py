"""Every test file of the repository is in some gate part (P2-TOOLS-TF1). A chunked directory takes
the top-level test_*.py files only, so a test directory nested inside one would be dropped without
a word; dev/tests was in no part at all."""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _gate(*args: str) -> list[str]:
    out = subprocess.run(
        ["bash", "dev/gate.sh", *args], cwd=REPO, check=True, capture_output=True, text=True
    )
    return out.stdout.split()


def _test_dirs() -> list[Path]:
    dirs = [*REPO.glob("packages/*/tests"), *REPO.glob("packages/tl-modules/*/tests")]
    dirs += [d for d in REPO.glob("tests/*") if d.is_dir() and d.name != "perf"]
    dirs.append(REPO / "dev" / "tests")
    return [d for d in dirs if d.is_dir()]


def test_every_test_file_is_in_a_gate_part() -> None:
    targets = {t for part in _gate("--list-parts") for t in _gate("--part", part, "--list-targets")}
    missing: list[str] = []
    for d in _test_dirs():
        for f in sorted(d.rglob("test_*.py")):
            rel = f.relative_to(REPO).as_posix()
            if not any(rel == t or rel.startswith(t.rstrip("/") + "/") for t in targets):
                missing.append(rel)
    assert not missing, (
        f"test files in no gate part (nested in a chunked directory?): {missing[:5]}"
    )


def test_dev_tests_is_a_part() -> None:
    assert "dev-tests" in _gate("--list-parts")
    assert _gate("--part", "dev-tests", "--list-targets") == ["dev/tests"]
