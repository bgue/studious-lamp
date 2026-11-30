"""The CI shard plan and workflow (P2-TOOLS-T2); parse and structure checks only."""

from __future__ import annotations

import json
import os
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


def _shards(n: int | None = None) -> list[dict]:
    cmd = ["bash", "dev/ci-shards.sh"] + ([str(n)] if n else [])
    out = subprocess.run(cmd, cwd=REPO, check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def _workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def test_every_part_is_in_exactly_one_shard() -> None:
    placed = [p for s in _shards() for p in s["parts"].split()]
    assert sorted(placed) == sorted(_parts())
    assert len(placed) == len(set(placed))


def test_default_is_eleven_shards_with_unique_ids() -> None:
    shards = _shards()
    assert len(shards) == 11
    assert len({s["id"] for s in shards}) == 11


def test_shard_sizes_within_2x_except_unsplittable_single_part() -> None:
    shards = [s for s in _shards() if len(s["parts"].split()) > 1]
    sizes = [s["files"] for s in shards]
    assert min(sizes) > 0
    assert max(sizes) <= 2 * min(sizes), sizes


def test_shard_count_argument() -> None:
    assert len(_shards(3)) == 3


def test_workflow_parses_and_triggers() -> None:
    wf = _workflow()
    on = wf.get("on", wf.get(True))
    assert on["push"]["branches"] == ["main", "p2/v3-forms", "p2/tools", "p2/ux1"]
    assert "pull_request" in on and "schedule" in on


def test_suite_jobs_have_postgres_and_require_postgres() -> None:
    jobs = _workflow()["jobs"]
    suite = jobs["suite"]
    assert suite["needs"] == "plan"
    assert suite["timeout-minutes"] == 25
    assert suite["strategy"]["fail-fast"] is False
    assert "fromJSON(needs.plan.outputs.shards)" in suite["strategy"]["matrix"]["shard"]
    assert suite["services"]["postgres"]["image"].startswith("postgres:")
    assert suite["env"]["TL_REQUIRE_POSTGRES"] == "1"
    assert suite["env"]["TL_PG_URL"].startswith("postgresql://")
    runs = " ".join(str(st.get("run", "")) for st in suite["steps"])
    assert "dev/gate.sh --postgres --part" in runs
    uses = [st.get("uses", "") for st in suite["steps"]]
    assert any(u.startswith("actions/upload-artifact@") for u in uses)


def test_plan_job_uses_the_script_and_main_keeps_its_test_run() -> None:
    jobs = _workflow()["jobs"]
    assert "dev/ci-shards.sh" in str(jobs["plan"]["steps"])
    test_step = next(st for st in jobs["check-and-test"]["steps"] if st.get("run") == "just test")
    assert "refs/heads/main" in test_step["if"]


def test_durations_balance_when_present(tmp_path: Path) -> None:
    parts = _parts()
    f = tmp_path / "d.txt"
    # one slow part, the rest 30 s each: weights come from seconds, not file counts
    f.write_text(
        "# fixture\n" + "".join(f"{p} {600 if i == 0 else 30}\n" for i, p in enumerate(parts))
    )
    env = {**os.environ, "TL_CI_DURATIONS": str(f)}
    out = subprocess.run(
        ["bash", "dev/ci-shards.sh"], cwd=REPO, check=True, capture_output=True, text=True, env=env
    )
    shards = json.loads(out.stdout)
    assert sorted(p for s in shards for p in s["parts"].split()) == sorted(parts)
    assert all(s["seconds"] <= 15 * 60 for s in shards), [s["seconds"] for s in shards]
    assert sum(s["seconds"] for s in shards) == 600 + 30 * (len(parts) - 1)


def test_incomplete_durations_fall_back_to_file_counts(tmp_path: Path) -> None:
    f = tmp_path / "d.txt"
    f.write_text(f"{_parts()[0]} 10\n")
    env = {**os.environ, "TL_CI_DURATIONS": str(f)}
    out = subprocess.run(
        ["bash", "dev/ci-shards.sh"], cwd=REPO, check=True, capture_output=True, text=True, env=env
    )
    assert all("seconds" not in s for s in json.loads(out.stdout))


def test_suite_concurrency_never_cancels_and_postgres_is_pinned() -> None:
    suite = _workflow()["jobs"]["suite"]
    assert suite["concurrency"]["cancel-in-progress"] is False
    assert "matrix.shard.id" in suite["concurrency"]["group"]
    assert suite["services"]["postgres"]["image"] == "postgres:16"


def test_other_jobs_skip_integration_branch_pushes_and_runs_are_not_cancelled() -> None:
    wf = _workflow()
    cond = "github.event_name != 'push' || github.ref == 'refs/heads/main'"
    others = [j for j in wf["jobs"] if j not in ("check-and-test", "plan", "suite")]
    assert others
    for j in others:
        assert wf["jobs"][j]["if"] == cond, j
    cancel = wf["concurrency"]["cancel-in-progress"]
    for b in ("p2/v3-forms", "p2/tools", "p2/ux1"):
        assert f"refs/heads/{b}" in cancel
    assert cancel.startswith("${{ !contains(")
