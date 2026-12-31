"""The CI shard plan and workflow (P2-TOOLS-T2); parse and structure checks only."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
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


BUDGET = 1500  # seconds: a shard's hosted-runner estimate (25 min); the job timeout is twice that
BASELINE = REPO / "docs" / "reports" / "P2-TOOLS" / "durations-baseline.txt"
MEASURED = (
    REPO / "docs" / "reports" / "P2-CI" / "ci-durations.txt"
)  # the committed seed (T3a); never edited here


def _baseline() -> dict[str, float]:
    rows = [ln.split() for ln in BASELINE.read_text().splitlines() if ln.strip() and ln[0] != "#"]
    return {r[0]: float(r[1]) for r in rows}


def test_default_plan_has_unique_ids_and_estimates_within_budget() -> None:
    shards = _shards()
    assert len({s["id"] for s in shards}) == len(shards)
    over = [s for s in shards if s["seconds"] > BUDGET]
    # only a shard holding one part may exceed the budget (the part cannot be split further)
    assert all(len(s["parts"].split()) == 1 for s in over), over
    # and every shard fits the job timeout
    assert all(s["seconds"] <= s["timeout"] * 60 for s in shards), over
    assert all(s["seconds"] <= 50 * 60 for s in shards if s["timeout"] == 50), over


def test_baseline_names_every_part_and_estimates_are_scaled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # the baseline path: the measured file (T3b) is pointed at a missing path
    monkeypatch.setenv("TL_CI_MEASURED", str(tmp_path / "missing.txt"))
    base = _baseline()
    parts = _parts()
    # chunked parts are named by the baseline either directly or through their whole directory
    for p in parts:
        stem = p.rsplit("-", 1)[0]
        assert p in base or stem in base or stem in ("tl-api", "tl-cli"), p
    total = sum(s["seconds"] for s in _shards())
    unscaled = sum(base.values())  # tl-api and tl-cli re-chunked since: same seconds in total
    assert total > 3 * unscaled * 0.8  # the runner scale (3.4x) is applied


def test_tl_tui_is_split_into_file_chunks() -> None:
    tui = [p for p in _parts() if p.startswith("tl-tui")]
    assert tui == [f"tl-tui-{i}" for i in range(1, len(tui) + 1)] and len(tui) >= 4
    placed = [p for s in _shards() for p in s["parts"].split() if p.startswith("tl-tui")]
    assert sorted(placed) == sorted(tui)


def test_tl_tui_chunks_spread_over_shards(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # baseline path (T3b): the measured file points at a missing path, so the x3.4 baseline applies
    monkeypatch.setenv("TL_CI_MEASURED", str(tmp_path / "missing.txt"))
    homes = {s["id"] for s in _shards() for p in s["parts"].split() if p.startswith("tl-tui-")}
    assert len(homes) >= 3  # one 1500 s shard cannot hold the whole directory at runner speed


def _measured_shards(measured: Path = MEASURED) -> list[dict]:
    """The plan under the measured seconds (T3b measured path); the committed seed by default."""
    env = {k: v for k, v in os.environ.items() if k != "TL_CI_DURATIONS"}
    env["TL_CI_MEASURED"] = str(measured)
    out = subprocess.run(
        ["bash", "dev/ci-shards.sh"], cwd=REPO, check=True, capture_output=True, text=True, env=env
    )
    return json.loads(out.stdout)


def test_tl_tui_chunks_fit_the_budget_under_measured_weights(tmp_path: Path) -> None:
    """T3b: under measured seconds every shard holding a tl-tui chunk is within the budget, and all
    four chunks are placed exactly once. A total that fits one budget (the measured tl-tui total,
    1238 s, does) may share one shard; first-fit may put the chunks in one shard or several, so the
    test does not require a spread. The tl-tui rows are fixed here (tl-tui-1..4 sum to 1238 s);
    every other row is the committed seed, so the packing may move when the seed is refreshed."""
    rows = [ln.split() for ln in MEASURED.read_text().splitlines() if ln.strip() and ln[0] != "#"]
    lines = ["# fixture: tl-tui chunks sum to 1238 s, the rest from the committed seed"]
    lines += [f"{r[0]} {r[1]} {r[2]}" for r in rows if not r[0].startswith("tl-tui")]
    lines += ["tl-tui-1 310 h", "tl-tui-2 310 h", "tl-tui-3 309 h", "tl-tui-4 309 h"]
    measured = tmp_path / "measured.txt"
    measured.write_text("\n".join(lines) + "\n")
    homes = [
        s
        for s in _measured_shards(measured)
        if any(p.startswith("tl-tui-") for p in s["parts"].split())
    ]
    placed = [p for s in homes for p in s["parts"].split() if p.startswith("tl-tui-")]
    assert len(placed) == 4 and set(placed) == {f"tl-tui-{i}" for i in range(1, 5)}, placed
    assert all(s["seconds"] <= BUDGET for s in homes), homes


def test_shard_count_argument() -> None:
    assert len(_shards(3)) == 3


def test_workflow_parses_and_triggers() -> None:
    wf = _workflow()
    on = wf.get("on", wf.get(True))
    assert on["push"]["branches"] == [
        "main",
        "p2/rt1",
        "p2/process-v3",
        "p2/field",
        "p2/siteforms",
        "p2/ci",
        "p2/register",
        "p2/qual",
        "p2/kit",
        "claude/wizardly-allen-m2v96s",
    ]
    assert "pull_request" in on and "schedule" in on and "workflow_dispatch" in on


def test_suite_jobs_have_postgres_and_require_postgres() -> None:
    jobs = _workflow()["jobs"]
    suite = jobs["suite"]
    assert suite["needs"] == "plan"
    assert suite["timeout-minutes"] == "${{ matrix.shard.timeout }}"
    assert suite["strategy"]["fail-fast"] is False
    assert suite["strategy"]["max-parallel"] == 20
    assert "fromJSON(needs.plan.outputs.shards)" in suite["strategy"]["matrix"]["shard"]
    assert suite["services"]["postgres"]["image"].startswith("postgres:")
    assert suite["env"]["TL_REQUIRE_POSTGRES"] == "1"
    assert suite["env"]["TL_PG_URL"].startswith("postgresql://")
    runs = " ".join(str(st.get("run", "")) for st in suite["steps"])
    assert "dev/gate.sh --postgres --part" in runs
    uses = [st.get("uses", "") for st in suite["steps"]]
    assert any(u.startswith("actions/upload-artifact@") for u in uses)
    upload = next(
        st for st in suite["steps"] if st.get("uses", "").startswith("actions/upload-artifact@")
    )
    assert upload["with"]["include-hidden-files"] is True  # .gate/ is hidden; v4 skips it otherwise


def test_a_stuck_shard_fails_its_step_before_the_job_times_out_and_keeps_its_text() -> None:
    """Run 46465488188: three shards hit the job timeout and kept nothing. The gate step times out
    first, and the steps after it (durations printed into the log, artifact upload) still run."""
    suite = _workflow()["jobs"]["suite"]
    steps = suite["steps"]
    gate = next(st for st in steps if "dev/gate.sh" in str(st.get("run", "")))
    assert gate["timeout-minutes"] == "${{ matrix.shard.step_timeout }}"
    for shard in _shards():  # the step always stops before the job
        assert shard["step_timeout"] < shard["timeout"]
    shown = next(st for st in steps if ".gate/durations" in str(st.get("run", "")))
    assert shown["if"] == "always()"
    assert steps.index(shown) > steps.index(gate)


def test_the_workflow_pins_the_runner_environment_the_suite_was_written_for() -> None:
    """Run 46401452909: typer forced colour on GITHUB_ACTIONS and the runner's newer interpreter
    shipped SQLite 3.54.1, which refuses the confidential list queries. Both are pinned."""
    env = _workflow()["env"]
    assert env["_TYPER_FORCE_DISABLE_TERMINAL"] == "1"
    assert "NO_COLOR" not in env  # Textual would render every tl-tui snapshot monochrome
    assert env["UV_PYTHON"] == "3.12.13"  # SQLite 3.53.1; 3.12.16 ships 3.54.1
    assert (REPO / ".python-version").read_text().strip() == "3.12.13"  # a fresh setup too


def test_plan_job_uses_the_script_and_main_runs_the_shards_not_the_serial_suite() -> None:
    jobs = _workflow()["jobs"]
    assert "dev/ci-shards.sh" in str(jobs["plan"]["steps"])
    full = (
        "github.event_name == 'push' || github.event_name == 'schedule' "
        "|| (github.event_name == 'workflow_dispatch' && inputs.parts == '')"
    )
    assert jobs["plan"]["if"] == full  # main, the nightly and a full-suite dispatch
    test_step = next(st for st in jobs["check-and-test"]["steps"] if st.get("run") == "just test")
    assert test_step["if"] == "github.event_name == 'pull_request'"  # not on push, main or nightly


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
    # 3.4x runner scale plus 60 s per part, packed within the budget; the slow part sits alone
    assert all(s["seconds"] <= BUDGET or len(s["parts"].split()) == 1 for s in shards), shards
    assert sum(s["seconds"] for s in shards) == (600 * 34 + 9) // 10 + 30 * 34 // 10 * (
        len(parts) - 1
    ) + 60 * len(parts)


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


def test_serial_duplicates_are_off_on_push_and_contract_stays_on_main() -> None:
    jobs = _workflow()["jobs"]
    off_push = "github.event_name != 'push' && github.event_name != 'workflow_dispatch'"
    assert jobs["parity"]["if"].endswith(off_push)
    assert jobs["test-tui"]["if"].endswith(off_push)
    for j in ("contract", "projection-determinism"):
        assert "refs/heads/main" in jobs[j]["if"], j
        assert "pull_request" in jobs[j]["if"], j
    # push runs happen only for the branch list, so the security job needs no list of its own
    assert jobs["security"]["if"] == "github.event_name != 'workflow_dispatch'"


def test_one_branch_list_unit_branches_stay_out_and_pushes_are_never_cancelled() -> None:
    wf = _workflow()
    branches = (wf.get("on") or wf[True])["push"]["branches"]
    assert "p2/ci" in branches
    assert not any("*" in b or b.startswith("p2/ux2-") for b in branches)
    text = WORKFLOW.read_text()
    assert text.count("refs/heads/p2/") == 0  # no second copy of the list
    assert wf["concurrency"]["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"


def test_no_job_pushes_so_every_checkout_drops_credentials() -> None:
    for name, job in _workflow()["jobs"].items():
        for st in job["steps"]:
            if str(st.get("uses", "")).startswith("actions/checkout@"):
                assert st.get("with", {}).get("persist-credentials") is False, name


def test_the_token_reaches_only_the_base_fetch_before_any_repo_code_runs() -> None:
    """UX2 wave security F2: only the base fetch carries the token; `uv sync` comes after."""
    wf = _workflow()
    steps = wf["jobs"]["check-and-test"]["steps"]
    names = [st.get("name") or st.get("run") or st.get("uses") for st in steps]
    assert names.index("Fetch the pin-guard base") < names.index("uv sync --all-packages --locked")
    holders = [n for n, st in zip(names, steps, strict=True) if "github.token" in str(st)]
    assert holders == ["Fetch the pin-guard base"]
    others = [job for k, job in wf["jobs"].items() if k != "check-and-test"]
    assert all("github.token" not in str(job) for job in others)


def test_dispatch_runs_named_parts_and_prints_the_red_tail() -> None:
    wf = _workflow()
    inputs = (wf.get("on") or wf[True])["workflow_dispatch"]["inputs"]
    assert inputs["parts"]["type"] == "string" and inputs["parts"]["required"] is False
    assert inputs["parts"]["default"] == ""  # empty means the whole suite
    assert inputs["postgres"]["type"] == "boolean"
    job = wf["jobs"]["parts"]
    assert job["if"] == "github.event_name == 'workflow_dispatch' && inputs.parts != ''"
    run = next(st["run"] for st in job["steps"] if "dev/gate.sh" in str(st.get("run", "")))
    assert "--postgres" in run and '--part "$part"' in run and "dev/gate-red-tail.sh" in run
    # every name is checked against the part list before anything runs
    assert run.index("--list-parts") < run.index('dev/gate.sh "${pg[@]}"')
    assert "grep -Fxq --" in run and "exit 2" in run.split("grep -Fxq --")[1].split("done")[0]
    web = [st for st in job["steps"] if "tl-web" in str(st.get("if", ""))]
    text = json.dumps(web)
    assert "setup-node" in text and "install --with-deps chromium" in text and "NODE_PATH" in text
    assert "PLAYWRIGHT_BROWSERS_PATH" in text and "PLAYWRIGHT_VERSION" in job["env"]
    assert "${{" not in run  # inputs reach the shell through env only
    assert "INPUT_PARTS" in job["env"] and "INPUT_POSTGRES" in job["env"]
    # a dispatch starts none of the other jobs
    for name, other in wf["jobs"].items():
        # plan and gate-green run on a full-suite dispatch
        if name in ("parts", "plan", "suite", "gate-green"):
            continue
        cond = other.get("if", "")
        assert "!= 'workflow_dispatch'" in cond or "'pull_request'" in cond, name
        assert "github.ref == 'refs/heads/main'" not in cond.replace("push' && github.ref", "")


def test_the_slow_file_is_a_part_of_its_own_with_a_job_timeout_that_fits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """test_paths_equal_old.py (85 cases, about 20 s each on Postgres) outran 50 min in a chunk."""
    # baseline path (T3b): the measured file points at a missing path, so the x3.4 baseline applies
    monkeypatch.setenv("TL_CI_MEASURED", str(tmp_path / "missing.txt"))
    shards = _shards()
    own = [sh for sh in shards if "tests-confidentiality-paths" in sh["parts"].split()]
    assert len(own) == 1 and own[0]["parts"] == "tests-confidentiality-paths"
    assert own[0]["timeout"] == 100 and own[0]["step_timeout"] == 92
    twin = [sh for sh in shards if "tests-confidentiality-twin" in sh["parts"].split()]
    assert len(twin) == 1 and twin[0]["parts"] == "tests-confidentiality-twin"
    assert twin[0]["timeout"] == 100 and twin[0]["step_timeout"] == 92
    # T4a: other shards follow the estimate: step = ceil(seconds / 40) within 42..92, job = step + 8
    others = [sh for sh in shards if sh is not own[0] and sh is not twin[0]]
    for sh in others:
        step = min(92, max(42, -(-sh["seconds"] // 40)))
        assert sh["timeout"] == step + 8, sh


def test_the_slow_file_shard_fits_its_job_timeout_under_measured_weights() -> None:
    """T3b: under the committed measured seconds the slow file (tests-confidentiality-paths, 862 s)
    sits in exactly one shard, which may share it with other parts; that shard's estimate plus
    overhead stays below the 100-minute job timeout; the gate step still stops before the job."""
    shards = _measured_shards()
    own = [sh for sh in shards if "tests-confidentiality-paths" in sh["parts"].split()]
    assert len(own) == 1, own
    assert own[0]["timeout"] == 100 and own[0]["step_timeout"] == 92
    assert own[0]["seconds"] < own[0]["timeout"] * 60, own[0]
    assert own[0]["step_timeout"] < own[0]["timeout"]


def _targets(part: str) -> list[str]:
    out = subprocess.run(
        ["bash", "dev/gate.sh", "--list-targets", "--part", part],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    return [Path(line).name for line in out.stdout.split()]


def test_every_confidentiality_file_runs_in_exactly_one_part() -> None:
    files = sorted(p.name for p in (REPO / "tests" / "confidentiality").glob("test_*.py"))
    seen: list[str] = []
    for part in _parts():
        if part.startswith("tests-confidentiality-"):
            seen += _targets(part)
    assert sorted(seen) == files
    assert _targets("tests-confidentiality-paths") == ["test_paths_equal_old.py"]
    assert _targets("tests-confidentiality-twin") == ["test_twin_walk.py"]


def test_shards_that_run_tl_web_install_pinned_cached_playwright() -> None:
    suite = _workflow()["jobs"]["suite"]
    version = suite["env"]["PLAYWRIGHT_VERSION"]
    assert version.count(".") == 2 and version[0].isdigit()  # pinned
    steps = suite["steps"]
    web = [s for s in steps if "tl-web" in str(s.get("if", ""))]
    text = json.dumps(web)
    assert "setup-node" in text and "actions/cache" in text
    assert "playwright@$PLAYWRIGHT_VERSION" in text and "install --with-deps chromium" in text
    assert "NODE_PATH" in text  # the tests read it
    # the browsers live under one absolute path, set before the cache and install steps: the tl-web
    # tests override XDG_CACHE_HOME, so the default ~/.cache location is not found
    assert "PLAYWRIGHT_BROWSERS_PATH=$RUNNER_TEMP/ms-playwright" in text
    assert "~/.cache/ms-playwright" not in text
    assert "runner.temp }}/ms-playwright" in text
    assert all(s["if"] == "contains(matrix.shard.parts, 'tl-web')" for s in web)
    # the install comes before the gate step, and the plan really has a shard with tl-web
    names = [s.get("name", "") for s in steps]
    gate_at = next(i for i, s in enumerate(steps) if "gate.sh" in s.get("run", ""))
    assert all(steps.index(s) < gate_at for s in web), names
    assert any("tl-web-1" in s["parts"].split() for s in _shards())


def test_dev_tests_is_a_part_in_a_shard_and_the_baseline_names_it() -> None:
    """dev/tests held the shard-coverage proof and ran nowhere in CI (P2-TOOLS-TF1)."""
    assert "dev-tests" in _parts()
    assert any("dev-tests" in s["parts"].split() for s in _shards())
    assert "dev-tests" in _baseline()


def test_the_pin_guard_gets_a_fetched_base_in_the_check_job() -> None:
    steps = _workflow()["jobs"]["check-and-test"]["steps"]
    names = [st.get("name") or st.get("run") for st in steps]
    assert names.index("Fetch the pin-guard base") < names.index("just check")
    fetch = next(st for st in steps if st.get("name") == "Fetch the pin-guard base")
    assert "git fetch" in fetch["run"] and "PIN_BASE" in fetch["run"]
    assert "${{" not in fetch["run"]  # event text only through env


def test_every_action_is_pinned_to_a_commit() -> None:
    """Every `uses:` names a full 40-hex commit, tag in a comment (TOOLS wave security F3)."""
    import re

    uses = re.findall(r"uses:\s*(\S+)", WORKFLOW.read_text())
    assert uses, "no actions found"
    unpinned = [u for u in uses if not re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u)]
    assert unpinned == [], f"actions not pinned to a commit: {unpinned}"
