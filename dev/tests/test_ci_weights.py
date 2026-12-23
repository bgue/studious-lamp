"""Shard weights from measured seconds (P2-CI-T3b): dev/ci-shards.sh.

Every numeric assertion points TL_CI_MEASURED at a tmp_path file, never the committed seed.
The last test runs on the committed file and asserts structure only."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASELINE = REPO / "docs" / "reports" / "P2-TOOLS" / "durations-baseline.txt"
OVERHEAD = 60  # TL_CI_OVERHEAD default, seconds per part


def _parts() -> list[str]:
    out = subprocess.run(
        ["bash", "dev/gate.sh", "--list-parts"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.split()


def _plan(measured: Path | None = None, durations: Path | None = None) -> list[dict]:
    env = {k: v for k, v in os.environ.items() if k not in ("TL_CI_MEASURED", "TL_CI_DURATIONS")}
    if measured is not None:
        env["TL_CI_MEASURED"] = str(measured)
    if durations is not None:
        env["TL_CI_DURATIONS"] = str(durations)
    out = subprocess.run(
        ["bash", "dev/ci-shards.sh"], cwd=REPO, check=True, capture_output=True, text=True, env=env
    )
    return json.loads(out.stdout)


def _write(path: Path, rows: dict[str, int]) -> Path:
    path.write_text("# test fixture\n" + "".join(f"{p} {s} h\n" for p, s in rows.items()))
    return path


def _siblings(parts: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for p in parts:
        m = re.fullmatch(r"(.*)-([0-9]+)", p)
        if m:
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    return counts


def _files(part: str, siblings: dict[str, int]) -> int:
    """Python twin of weight_of in dev/ci-shards.sh: the test-file count (a chunk is its share)."""
    base, k = part, 1
    m = re.fullmatch(r"(.*)-([0-9]+)", part)
    if m and m.group(1) in siblings:
        base, k = m.group(1), siblings[m.group(1)]
    for d in (
        f"packages/{base}/tests",
        f"dev/{base.removeprefix('dev-')}",
        f"packages/tl-modules/{base.removeprefix('mod-')}/tests",
        f"tests/{base.removeprefix('tests-')}",
    ):
        if (REPO / d).is_dir():
            c = len(list((REPO / d).rglob("test_*.py")))
            return -(-c // k)
    return 1


def test_measured_file_is_used_without_scale(tmp_path: Path) -> None:
    parts = _parts()
    secs = {p: 30 for p in parts}
    heavy = "dev-tests"  # never chunked, so the name stays a part
    assert heavy in parts
    secs[heavy] = 1600  # over the budget with its overhead: alone in its shard
    shards = _plan(_write(tmp_path / "m.txt", secs))
    assert sum(s["seconds"] for s in shards) == sum(secs.values()) + OVERHEAD * len(parts)
    home = next(s for s in shards if heavy in s["parts"].split())
    assert home["parts"] == heavy and home["seconds"] == 1600 + OVERHEAD


def test_missing_measured_file_gives_the_baseline_plan(tmp_path: Path) -> None:
    missing = _plan(tmp_path / "missing.txt")
    baseline = _plan(durations=BASELINE)
    assert missing == baseline


def test_sibling_average_fills_a_missing_chunk(tmp_path: Path) -> None:
    parts = _parts()
    rows = {p: 100 for p in parts if p != "tl-tui-2"}
    rows.update({"tl-tui-1": 100, "tl-tui-3": 300, "tl-tui-4": 200})  # average 200 for the gap
    shards = _plan(_write(tmp_path / "m.txt", rows))
    gap = 200  # sibling average of the three measured chunks
    assert sum(s["seconds"] for s in shards) == sum(rows.values()) + gap + OVERHEAD * len(parts)


def test_missing_part_without_siblings_gets_files_times_the_measured_rate(tmp_path: Path) -> None:
    parts = _parts()
    missing = "dev-tests"  # a whole directory, not chunked: its own test-file count
    rows = {p: 10 + 7 * i for i, p in enumerate(parts) if p != missing}
    sib = _siblings(parts)
    sum_s = sum(rows.values())
    sum_f = sum(_files(p, sib) for p in rows)
    rate = sum_s // sum_f  # S: integer measured seconds per test file over the rows
    expected = _files(missing, sib) * rate
    shards = _plan(_write(tmp_path / "m.txt", rows))
    total = sum(s["seconds"] for s in shards)
    assert total == sum_s + expected + OVERHEAD * len(parts)


def test_committed_file_places_every_current_part_in_exactly_one_shard() -> None:
    parts = _parts()
    shards = _plan()  # the committed seed (default path)
    ids = [s["id"] for s in shards]
    placed = [p for s in shards for p in s["parts"].split()]
    assert len(ids) == len(set(ids))
    assert sorted(placed) == sorted(parts)
    assert len(placed) == len(set(placed))
