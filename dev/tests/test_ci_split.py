"""The longest flat test directories are split in two chunks each, and the committed durations
file is the T3a tool's output (P2-CI, T4b): whole names are gone from the part list, the header is
present, and measured rows number at least 60. tl-core is split too (P2-CI-SP5): its chunks take the
nested test directories, and its slowest file is a part of its own. tl-web has three chunks."""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DURATIONS = REPO / "docs" / "reports" / "P2-CI" / "ci-durations.txt"
SPLIT = [
    "mod-documents",
    "tl-mcp",
    "mod-models",
    "mod-route",
    "mod-quality",
    "mod-awp",
    "mod-completions",
    "mod-techreg",
    "tl-web",
]


def _parts() -> list[str]:
    out = subprocess.run(
        ["bash", "dev/gate.sh", "--list-parts"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.split()


def test_split_parts_have_at_least_two_chunks_each() -> None:
    parts = _parts()
    for name in SPLIT:
        assert f"{name}-1" in parts, f"{name}-1 missing from the part list"
        assert f"{name}-2" in parts, f"{name}-2 missing from the part list"


def test_whole_split_names_are_gone() -> None:
    parts = _parts()
    for name in SPLIT:
        assert name not in parts, f"{name} still a whole part"


def test_every_file_of_a_split_directory_runs_in_exactly_one_part() -> None:
    parts = _parts()
    for name in SPLIT:
        folder = f"tl-modules/{name.removeprefix('mod-')}" if name.startswith("mod-") else name
        tests = REPO / "packages" / folder / "tests"
        files = sorted(p.relative_to(REPO).as_posix() for p in tests.rglob("test_*.py"))
        chunks = [p for p in parts if p.rpartition("-")[0] == name]
        assert files and sorted(t for p in chunks for t in _targets(p)) == files, name


CORE = REPO / "packages" / "tl-core" / "tests"
STOPWINS = "test_channels_formfill_stopwins.py"
BUDGET = 1500  # seconds: 25 minutes on both adapters


def _targets(part: str) -> list[str]:
    out = subprocess.run(
        ["bash", "dev/gate.sh", "--part", part, "--list-targets"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.split()


def _core_parts() -> list[str]:
    return [p for p in _parts() if p == "tl-core" or p.startswith("tl-core-")]


def test_every_tl_core_file_runs_in_exactly_one_part() -> None:
    parts = _core_parts()
    assert "tl-core" not in parts and len(parts) >= 3, parts
    files = sorted(p.relative_to(REPO).as_posix() for p in CORE.rglob("test_*.py"))
    assert any(f.count("/") > 3 for f in files), "no nested test file: the recursion is untested"
    assert sorted(t for p in parts for t in _targets(p)) == files


def test_the_stop_wins_file_is_a_part_of_its_own() -> None:
    assert _targets("tl-core-stopwins") == [f"packages/tl-core/tests/{STOPWINS}"]


def test_no_tl_core_part_is_estimated_over_25_minutes() -> None:
    rows = {
        line.split()[0]: int(line.split()[1])
        for line in DURATIONS.read_text().splitlines()
        if line and not line.startswith("#")
    }
    core_rows = {name for name in rows if name == "tl-core" or name.startswith("tl-core-")}
    assert core_rows == set(_core_parts()), "re-chunked without fresh rows"
    for part in _core_parts():
        assert rows[part] <= BUDGET, (part, rows[part])


def test_durations_file_has_header_and_well_formed_rows() -> None:
    lines = DURATIONS.read_text().splitlines()
    assert lines[0].startswith("# ci-durations:"), lines[:1]
    assert lines[1].startswith("# source:"), lines[1:2]
    assert lines[2].startswith("# ratio:"), lines[2:3]
    rows = [line for line in lines if line and not line.startswith("#")]
    assert rows, "no part rows"
    for row in rows:
        fields = row.split()
        assert len(fields) == 3, f"bad row: {row!r}"
        name, sec, kind = fields
        assert name, row
        assert sec.isdigit(), f"seconds not an int: {row!r}"
        assert kind in ("h", "e"), f"kind not h or e: {row!r}"


def test_durations_file_has_at_least_sixty_measured_rows() -> None:
    measured = [
        line
        for line in DURATIONS.read_text().splitlines()
        if line and not line.startswith("#") and line.split()[2:] == ["h"]
    ]
    assert len(measured) >= 60, f"only {len(measured)} measured rows"
