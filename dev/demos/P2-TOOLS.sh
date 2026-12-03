#!/usr/bin/env bash
# Demo for the P2-TOOLS wave: one script, one function per clause (clause_1 .. clause_8). A unit adds its own
# clause function and its number to CLAUSES; it never edits another unit's clause. Prints the wall time and
# `PASS clause N` after a real check; any failed check exits 1.
# Usage: dev/demos/P2-TOOLS.sh [N...]   (no argument: every clause)
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$root"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
CLAUSES=(1 2 8)

step() { printf '\n== %s\n' "$*"; }
fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
expect() { # expect <text> <fixed string>
  grep -qF -- "$2" <<<"$1" || { echo "$1" >&2; fail "expected '$2'"; }
}
refute() { # refute <text> <fixed string>
  if grep -qF -- "$2" <<<"$1"; then echo "$1" >&2; fail "did not expect '$2'"; fi
}
pass() { echo "PASS clause $1"; }

# --- clauses 1-2: a fixture of three tiny test dirs under the real dev/gate.sh ------------------------------
fixture() {
  fx="$work/fx"
  rm -rf "$fx"; mkdir -p "$fx/bin"
  printf '#!/usr/bin/env bash\n[ "$1" = run ] && shift\nexec "$@"\n' >"$fx/bin/uv"; chmod +x "$fx/bin/uv"
  pybin="$(dirname "$(uv run python -c 'import sys; print(sys.executable)' 2>/dev/null)")"
  export PATH="$fx/bin:$pybin:$PATH" TL_HEAVY_LOCK_DIR="$work/locks"
  repo="$fx/repo"; mkdir -p "$repo/dev/lib" "$repo/packages/tl-a/tests" "$repo/packages/tl-b/tests" "$repo/tests/c"
  cp dev/gate.sh "$repo/dev/"; cp dev/lib/heavy.sh "$repo/dev/lib/"
  printf '.gate/\n__pycache__/\n' >"$repo/.gitignore"
  for f in packages/tl-a/tests/test_a.py packages/tl-b/tests/test_b.py; do echo 'def test_ok(): pass' >"$repo/$f"; done
  # part 3 hangs until $work/go exists (a file outside the tree): the run is killed there
  printf 'import os, time\n\ndef test_c():\n    if not os.path.exists("%s/go"):\n        time.sleep(300)\n' "$work" >"$repo/tests/c/test_c.py"
  (cd "$repo" && git init -q && git add -A && git -c user.name=d -c user.email=d@x.invalid commit -q -m base)
}
gate() { (cd "$repo" && bash dev/gate.sh "$@" 2>&1); }

clause_1() {
  step "clause 1: kill the gate in part 3, rerun: parts 1-2 skip (ok), part 3 runs"
  fixture
  (cd "$repo" && exec timeout 200 bash dev/gate.sh >"$work/run1.out" 2>&1) &
  local pid=$! n=0
  until [ -f "$repo/.gate/ok/sqlite/tl-b" ] && [ -f "$repo/.gate/tests-c.log" ]; do
    sleep 0.3; n=$((n + 1)); [ "$n" -lt 300 ] || fail "parts 1-2 never finished"
  done
  sleep 1
  kill -KILL -- "-$pid" 2>/dev/null || true   # timeout leads its own process group: gate and pytest die together
  wait "$pid" 2>/dev/null || true
  [ ! -f "$repo/.gate/ok/sqlite/tests-c" ] || fail "killed part left a key"
  echo "killed in part 3; keys kept: $(ls "$repo/.gate/ok/sqlite" | tr '\n' ' ')"
  out="$(touch "$work/go"; gate)"
  echo "$out"
  expect "$out" "part tl-a: skip (ok)"
  expect "$out" "part tl-b: skip (ok)"
  refute "$out" "part tests-c: skip"
  expect "$out" "part tests-c: exit 0"
  expect "$out" "gate: PASS"
  pass 1
}

clause_2() {
  step "clause 2: an untracked file stales every key; a test edit only its own part; a helper edit every key"
  fixture
  touch "$work/go"
  gate >/dev/null
  out="$(gate)"
  expect "$out" "part tests-c: skip (ok)"
  echo "unchanged tree: all three parts skip"
  echo "scratch" >"$repo/scratch.txt"
  out="$(gate)"; echo "$out"
  refute "$out" "skip (ok)"
  # G1 key rule (a): a test_*.py edit re-runs only its own directory's part; the others keep their keys
  echo "# edit" >>"$repo/packages/tl-a/tests/test_a.py"
  out="$(gate)"; echo "$out"
  expect "$out" "part tl-a: exit 0"
  expect "$out" "part tl-b: skip (ok)"
  expect "$out" "part tests-c: skip (ok)"
  # a helper (conftest) edit is in every key: all three re-run
  echo "# helper" >"$repo/packages/tl-a/tests/conftest.py"
  out="$(gate)"; echo "$out"
  refute "$out" "skip (ok)"
  expect "$out" "gate: PASS"
  pass 2
}

# --- clause 8 (T2): the CI workflow parses; the shards cover every part once, each with the postgres service ----
clause_8() {
  step "clause 8: workflow YAML, shard plan, postgres per shard"
  uv run python -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml"))' || fail "ci.yml does not parse"
  plan="$(bash dev/ci-shards.sh)"
  PLAN="$plan" uv run python - <<'PY'
import json, os, subprocess, yaml
shards = json.loads(os.environ["PLAN"])
parts = subprocess.run(["bash", "dev/gate.sh", "--list-parts"], check=True, capture_output=True, text=True).stdout.split()
placed = [p for s in shards for p in s["parts"].split()]
assert sorted(placed) == sorted(parts) and len(set(placed)) == len(placed), "a part is missing or twice"
suite = yaml.safe_load(open(".github/workflows/ci.yml"))["jobs"]["suite"]
assert "postgres" in suite["services"] and suite["env"]["TL_REQUIRE_POSTGRES"] == "1"
for s in shards:
    print(f"{s['id']}: {s['files']:4d} files, {len(s['parts'].split()):2d} parts")
print(f"{len(shards)} shards, {len(parts)} parts, each once; postgres service and TL_REQUIRE_POSTGRES=1 set")
PY
  pass 8
}

start=$SECONDS
for c in "${@:-${CLAUSES[@]}}"; do "clause_$c"; done
echo
echo "wall time: $((SECONDS - start)) s"
