"""Plan fit (P2-CI-T4a): heaviest shard first, timeouts from the estimate, the gate step's part cap.

Every numeric assertion points TL_CI_MEASURED at a tmp_path file, never the committed seed.
The workflow checks parse the YAML and pin text only."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"


def _parts() -> list[str]:
    out = subprocess.run(
        ["bash", "dev/gate.sh", "--list-parts"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.split()


def _plan(measured: Path, **extra: str) -> list[dict]:
    env = {k: v for k, v in os.environ.items() if k not in ("TL_CI_MEASURED", "TL_CI_DURATIONS")}
    env["TL_CI_MEASURED"] = str(measured)
    env.update(extra)
    out = subprocess.run(
        ["bash", "dev/ci-shards.sh"], cwd=REPO, check=True, capture_output=True, text=True, env=env
    )
    return json.loads(out.stdout)


def _write(path: Path, rows: list[str]) -> Path:
    path.write_text("# test fixture\n" + "\n".join(rows) + "\n")
    return path


def _alone(tmp_path: Path, seconds: int, flag: str = "h") -> dict:
    """The shard holding `tl-core` alone: budget 1 and no overhead put the heavy part in its own
    shard, and the zero-weight parts in a second shard (so no long part shares the heavy one)."""
    rows = [f"{p} {seconds if p == HEAVY else 0} {flag if p == HEAVY else 'h'}" for p in _parts()]
    shards = _plan(_write(tmp_path / "m.txt", rows), TL_CI_OVERHEAD="0", TL_CI_BUDGET="1")
    (shard,) = [s for s in shards if s["parts"].split() == [HEAVY]]
    assert shard["seconds"] == seconds
    return shard


HEAVY = "tl-core"


def test_shards_print_heaviest_first_with_ids_renumbered(tmp_path: Path) -> None:
    parts = _parts()
    rows = [f"{p} {(i * 37) % 450} h" for i, p in enumerate(parts)]
    shards = _plan(_write(tmp_path / "m.txt", rows))
    secs = [s["seconds"] for s in shards]
    assert secs == sorted(secs, reverse=True), secs
    assert [s["id"] for s in shards] == [f"shard-{i}" for i in range(1, len(shards) + 1)]
    assert sorted(p for s in shards for p in s["parts"].split()) == sorted(parts)


def test_shard_count_argument_keeps_heaviest_first(tmp_path: Path) -> None:
    parts = _parts()
    rows = [f"{p} {(i * 53) % 400} h" for i, p in enumerate(parts)]
    measured = _write(tmp_path / "m.txt", rows)
    out = subprocess.run(
        ["bash", "dev/ci-shards.sh", "20"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "TL_CI_MEASURED": str(measured), "TL_CI_DURATIONS": ""},
    )
    shards = json.loads(out.stdout)
    assert len(shards) == 20
    secs = [s["seconds"] for s in shards]
    assert secs == sorted(secs, reverse=True), secs
    assert [s["id"] for s in shards] == [f"shard-{i}" for i in range(1, 21)]


def test_a_shard_of_2000_seconds_gets_step_50_and_job_58(tmp_path: Path) -> None:
    shard = _alone(tmp_path, 2000)
    assert (shard["step_timeout"], shard["timeout"]) == (50, 58)


def test_a_shard_of_600_seconds_gets_the_floor_42_and_job_50(tmp_path: Path) -> None:
    shard = _alone(tmp_path, 600)
    assert (shard["step_timeout"], shard["timeout"]) == (42, 50)


def test_the_step_is_capped_at_92_and_the_job_at_100(tmp_path: Path) -> None:
    shard = _alone(tmp_path, 4000)  # ceil(4000 / 40) = 100, capped at 92
    assert (shard["step_timeout"], shard["timeout"]) == (92, 100)


def test_an_estimated_row_gets_the_long_timeout(tmp_path: Path) -> None:
    shard = _alone(tmp_path, 600, flag="e")  # 600 s would be 42 on a measured row
    assert (shard["step_timeout"], shard["timeout"]) == (92, 100)


def test_a_directory_row_is_shared_over_its_chunks(tmp_path: Path) -> None:
    parts = _parts()
    chunks = [p for p in parts if re.fullmatch(r"tl-tui-[0-9]+", p)]
    assert len(chunks) == 4, chunks  # the T3b split: tl-tui-1..4
    rows = [f"{p} 10 h" for p in parts if p not in chunks]
    rows.append("tl-tui 400 h")  # no tl-tui-N rows: 400 / 4 = 100 each
    shards = _plan(_write(tmp_path / "m.txt", rows), TL_CI_OVERHEAD="0", TL_CI_BUDGET="100000")
    expected = 10 * (len(parts) - len(chunks)) + 400
    assert len(shards) == 1 and shards[0]["seconds"] == expected, shards[0]["seconds"]


def test_the_plan_job_passes_20_slots_and_the_gate_step_gives_parts_their_time() -> None:
    wf = yaml.safe_load(WORKFLOW.read_text())
    suite = wf["jobs"]["suite"]
    assert suite["strategy"]["max-parallel"] == 20
    plan_runs = " ".join(str(st.get("run", "")) for st in wf["jobs"]["plan"]["steps"])
    assert "dev/ci-shards.sh 20" in plan_runs
    gate = next(
        st for st in suite["steps"] if "dev/gate.sh --postgres --part" in str(st.get("run", ""))
    )
    assert gate["env"]["STEP_TIMEOUT"] == "${{ matrix.shard.step_timeout }}"
    assert "TL_GATE_PART_CAP" in gate["run"] and "deadline" in gate["run"]
