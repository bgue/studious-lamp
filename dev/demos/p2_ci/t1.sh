#!/usr/bin/env bash
# P2-CI-T1 clause: the ci.yml push list, the nightly, gate-green and the full-suite dispatch.
# "before" is read from the pinned base commit; "after" from the working file. Exits 1 on any value not as stated.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$REPO"
BASE=${BASE:-be8d99e88}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git show "$BASE:.github/workflows/ci.yml" > "$tmp/base.yml"

PY='
import sys, yaml

def load(path):
    return yaml.safe_load(open(path))

def wf_on(wf):
    return wf.get("on", wf.get(True))

def holds(cond, event, parts):
    # evaluate a workflow if-expression for one event; the expressions used here are plain && || == != and ()
    if cond is None:
        return True
    expr = cond.replace("always()", "True")
    expr = expr.replace("github.event_name", repr(event)).replace("inputs.parts", repr(parts))
    expr = expr.replace("&&", " and ").replace("||", " or ")
    return bool(eval(expr, {"__builtins__": {}}, {}))

def nightly_runs_just_test(wf):
    steps = wf["jobs"].get("check-and-test", {}).get("steps", [])
    for st in steps:
        if st.get("run") == "just test":
            return "yes" if holds(st.get("if"), "schedule", "") else "no"
    return "no"

def gate_needs(wf):
    job = wf["jobs"].get("gate-green")
    if job is None:
        return "none"
    return ",".join(job["needs"])

def full_suite_dispatch(wf):
    plan = wf["jobs"].get("plan")
    suite = wf["jobs"].get("suite")
    if plan is None or suite is None or suite.get("needs") != "plan":
        return "no"
    return "yes" if holds(plan.get("if"), "workflow_dispatch", "") else "no"

base, work, integ = load(sys.argv[1]), load(sys.argv[2]), sys.argv[3]
names = {"main"}
for line in open(integ):
    fields = line.split()
    if fields and not line.lstrip().startswith("#") and fields[0] in ("integration", "default"):
        names.add(fields[1])

rows = []
rows.append(("push branches", str(len(wf_on(base)["push"]["branches"])), str(len(wf_on(work)["push"]["branches"]))))
rows.append(("nightly runs just test", nightly_runs_just_test(base), nightly_runs_just_test(work)))
rows.append(("gate-green needs", gate_needs(base), gate_needs(work)))
rows.append(("full-suite dispatch", full_suite_dispatch(base), full_suite_dispatch(work)))

expect = {
    "push branches": str(len(names)),
    "nightly runs just test": "no",
    "gate-green needs": "plan,suite,check-and-test",
    "full-suite dispatch": "yes",
}
bad = []
for label, _before, after in rows:
    if after != expect[label]:
        bad.append(f"{label}: after={after} expected={expect[label]}")
if set(wf_on(work)["push"]["branches"]) != names or len(wf_on(work)["push"]["branches"]) != len(names):
    bad.append("push branches differ from main plus the integration file")
for label, before, after in rows:
    print(f"ROW {label} | {before} | {after}")
if bad:
    print("FAIL T1: " + "; ".join(bad))
    sys.exit(1)
'
uv run python -c "$PY" "$tmp/base.yml" "$REPO/.github/workflows/ci.yml" "$REPO/dev/integration-branches.txt" || { echo "FAIL T1"; exit 1; }
echo "PASS T1"
