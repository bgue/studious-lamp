"""The three longest flat test directories are split in two chunks each, and the committed durations
file is the T3a tool's output (P2-CI, T4b): whole names are gone from the part list, the header is
present, and measured rows number at least 60. tl-core and tl-web stay whole: their test trees nest
test directories, which the chunk list does not recurse into; `test_gate_coverage.py` fails if a
chunked directory ever holds a nested test file."""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DURATIONS = REPO / "docs" / "reports" / "P2-CI" / "ci-durations.txt"
SPLIT = ["mod-documents", "tl-mcp", "mod-models"]


def _parts() -> list[str]:
    out = subprocess.run(
        ["bash", "dev/gate.sh", "--list-parts"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.split()


def test_split_parts_have_two_chunks_each() -> None:
    parts = _parts()
    for name in SPLIT:
        assert f"{name}-1" in parts, f"{name}-1 missing from the part list"
        assert f"{name}-2" in parts, f"{name}-2 missing from the part list"


def test_whole_split_names_are_gone() -> None:
    parts = _parts()
    for name in SPLIT:
        assert name not in parts, f"{name} still a whole part"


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
