"""The CI workflow push list, dispatch, gate-green job and summary upload (P2-CI-T1).

Parse and script checks only.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"
INTEGRATION = REPO / "dev" / "integration-branches.txt"
# the pinned upload-artifact, without its comment
PIN = "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02"
FULL = (
    "github.event_name == 'push' || github.event_name == 'schedule' "
    "|| (github.event_name == 'workflow_dispatch' && inputs.parts == '')"
)


def _workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def _on(wf: dict) -> dict:
    return wf.get("on", wf.get(True))


def _integration_names() -> set[str]:
    names: set[str] = set()
    for line in INTEGRATION.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        kind, branch = line.split()[:2]
        if kind in ("integration", "default"):
            names.add(branch)
    return names


def test_push_branches_are_main_plus_the_integration_file() -> None:
    branches = _on(_workflow())["push"]["branches"]
    assert set(branches) == {"main"} | _integration_names()
    assert len(branches) == len(set(branches))  # no duplicates
    assert not any("*" in b for b in branches)
    assert "p2/ci" in branches
    assert not any(b.startswith("p2/ux2-") for b in branches)  # unit branches stay out


def test_dispatch_parts_is_optional_and_empty_means_the_suite() -> None:
    inputs = _on(_workflow())["workflow_dispatch"]["inputs"]
    assert inputs["parts"]["required"] is False
    assert inputs["parts"]["default"] == ""
    assert "whole suite" in inputs["parts"]["description"]


def test_conditions_select_the_full_suite_and_the_named_parts() -> None:
    jobs = _workflow()["jobs"]
    for name in ("plan", "gate-green"):
        cond = jobs[name]["if"]
        assert "inputs.parts == ''" in cond and "schedule" in cond, name
    assert "inputs.parts != ''" in jobs["parts"]["if"]
    just_test = [st for st in jobs["check-and-test"]["steps"] if st.get("run") == "just test"]
    assert len(just_test) == 1
    assert just_test[0]["if"] == "github.event_name == 'pull_request'"


def test_check_and_test_runs_on_a_full_suite_dispatch_not_on_a_named_one() -> None:
    cond = _workflow()["jobs"]["check-and-test"]["if"]
    assert cond == "github.event_name != 'workflow_dispatch' || inputs.parts == ''"


def test_suite_waits_on_plan_only() -> None:
    suite = _workflow()["jobs"]["suite"]
    assert suite["needs"] == "plan"
    assert "if" not in suite


def test_gate_green_needs_plan_suite_and_check_and_test_only() -> None:
    gate = _workflow()["jobs"]["gate-green"]
    assert set(gate["needs"]) == {"plan", "suite", "check-and-test"}
    assert "security" not in gate["needs"]
    assert gate["if"].startswith("always()")
    assert gate["if"] == f"always() && ({FULL})"
    assert gate["runs-on"] == "ubuntu-latest"
    assert gate["timeout-minutes"] == 5
    assert not any("actions/checkout" in str(st.get("uses", "")) for st in gate["steps"])
    assert "permissions" not in gate


def _run_gate(results: dict[str, str]) -> subprocess.CompletedProcess[str]:
    gate = _workflow()["jobs"]["gate-green"]
    script = gate["steps"][0]["run"]
    env = {
        "PATH": "/usr/bin:/bin",
        "PLAN": results["plan"],
        "SUITE": results["suite"],
        "CHECK": results["check-and-test"],
    }
    return subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True)


def test_gate_green_passes_when_every_needed_job_succeeded() -> None:
    res = _run_gate({"plan": "success", "suite": "success", "check-and-test": "success"})
    assert res.returncode == 0, res.stdout + res.stderr
    assert "gate: PASS" in res.stdout


@pytest.mark.parametrize("job", ["plan", "suite", "check-and-test"])
@pytest.mark.parametrize("bad", ["skipped", "failure", "cancelled"])
def test_gate_green_fails_on_any_job_that_is_not_success(job: str, bad: str) -> None:
    results = {"plan": "success", "suite": "success", "check-and-test": "success"}
    results[job] = bad
    res = _run_gate(results)
    assert res.returncode == 1, res.stdout + res.stderr
    assert "gate: FAIL" in res.stdout


def test_suite_uploads_the_live_summary_always_with_the_pinned_action() -> None:
    steps = _workflow()["jobs"]["suite"]["steps"]
    summary = [st for st in steps if st.get("with", {}).get("path") == ".gate/summary-live.txt"]
    assert len(summary) == 1
    step = summary[0]
    assert step["if"] == "always()"
    assert step["uses"] == PIN
    assert "summary-live-" in step["with"]["name"] and "matrix.shard.id" in step["with"]["name"]
    assert step["with"]["include-hidden-files"] is True
    assert step["with"]["retention-days"] == 30
    failure_upload = [st for st in steps if st.get("if") == "failure()"]
    assert len(failure_upload) == 1 and failure_upload[0]["uses"] == PIN


def test_security_stays_read_only_and_secret_free() -> None:
    wf = _workflow()
    assert wf["permissions"] == {"contents": "read"}
    for name, job in wf["jobs"].items():
        assert "permissions" not in job, name
    text = WORKFLOW.read_text()
    assert "secrets." not in text
    assert "NO_COLOR" not in wf["env"]
