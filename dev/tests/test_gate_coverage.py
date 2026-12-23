"""Every test file of the repository is in some gate part (P2-TOOLS-TF1). A chunked directory takes
its test_*.py files at any depth (P2-CI-SP5); this proves none is dropped, and dev/tests was in no
part at all."""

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
        f"test files in no gate part (left out of its directory's chunks?): {missing[:5]}"
    )


def test_dev_tests_is_a_part() -> None:
    assert "dev-tests" in _gate("--list-parts")
    assert _gate("--part", "dev-tests", "--list-targets") == ["dev/tests"]


def test_no_test_file_has_a_name_the_chunks_do_not_take() -> None:
    """pytest also runs ``*_test.py``; the chunks and the check above take ``test_*.py`` only."""
    odd = [
        f.relative_to(REPO).as_posix()
        for d in _test_dirs()
        for f in sorted(d.rglob("*_test.py"))
        if not f.name.startswith("test_")
    ]
    assert not odd, f"name these test_*.py, or no chunk runs them: {odd[:5]}"
