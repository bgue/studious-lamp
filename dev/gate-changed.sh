#!/usr/bin/env bash
# Fast gate for the files a branch changed (process-v3 rules 7 and 8, V3-P2). Steps, stopping at the first red,
# each printing one line (full output of the test steps goes to .gate/changed-<step>.log):
#   ruff      ruff check and ruff format --check on the changed .py files
#   pyright   pyright on the changed .py files
#   commit    dev/commit-check.sh <base> (model names outside trailers, and in docs/reports)
#   devtests  bash dev/gate.sh dev/tests, when any file under dev/ changed (light: no heavy lock)
#   tests     bash dev/gate.sh <paths>: the test FILES the diff can affect (dev/tools/test_map.py: import graph,
#             full transitive closure; fallbacks to a package tests dir, a subtree, or the whole suite for a changed
#             root conftest.py, pyproject.toml or uv.lock), after the always-set (the confidentiality walks, globbed
#             on every run: packages/*/tests/*walk*, *confidential*, test_hidden_sql_size.py, tests/confidentiality
#             walks, twin_channels users, the two equal_old files). --dry-run prints the reason for each file.
#   gate-pg   bash dev/gate.sh --postgres tests/confidentiality, only when the diff touches packages/tl-adapters/,
#             packages/tl-core/src/tl_core/confidentiality.py or a projectors/ path
#   perf      bash dev/gate.sh tests/perf, when tests/perf exists
# The heavy steps (tests, gate-pg, perf) take one of two heavy slots: tl-heavy.lock, else tl-heavy.2.lock, in
# TL_HEAVY_LOCK_DIR (default /tmp/claude-0); when both are busy they wait on the first. A slot is held on an fd
# that the command does not inherit.
#
# Usage: dev/gate-changed.sh [--dry-run] [BASE]
#   BASE        a ref or sha (default: git merge-base HEAD p2/v3-forms, else origin/claude/wizardly-allen-m2v96s)
#   --dry-run   print the plan (steps and paths) and run nothing
# Changed files: committed and uncommitted changes since the merge-base of BASE and HEAD, plus untracked files
# that are not ignored. A changed justfile or dev/gate.sh is reported as mapping to no tests.
# Last line: gate: PASS, gate: FAIL, or gate: DRY-RUN. Exit 0 only on PASS.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2

usage() {
  echo "usage: dev/gate-changed.sh [--dry-run] [BASE]" >&2
  exit 2
}

dry=0
base=""
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1; shift ;;
    -h|--help) usage ;;
    -*) echo "gate-changed: unknown option: $1" >&2; usage ;;
    *)
      [ -z "$base" ] || usage
      base="$1"; shift ;;
  esac
done

base_note="given"
if [ -z "$base" ]; then
  if merged="$(git merge-base HEAD p2/v3-forms 2>/dev/null)"; then
    base="$merged"
    base_note="merge-base with p2/v3-forms"
  else
    base="origin/claude/wizardly-allen-m2v96s"
    base_note="fallback"
  fi
fi
if ! base_sha="$(git rev-parse --verify -q "$base^{commit}")"; then
  echo "gate-changed: base not found: $base" >&2
  exit 2
fi
base_short="$(git rev-parse --short=7 "$base_sha")"

# Changed files since the merge-base (sorted, unique), existing or deleted.
fork="$(git merge-base "$base_sha" HEAD)"
mapfile -t files < <({ git diff --name-only --no-renames "$fork"; git ls-files --others --exclude-standard; } \
  | sed '/^$/d' | sort -u)

py=()
warns=()
pg=0
dev_changed=0
for f in "${files[@]}"; do
  case "$f" in
    *.py) if [ -f "$f" ]; then py+=("$f"); fi ;;
  esac
  case "$f" in
    justfile|dev/gate.sh) warns+=("warn: $f maps to no tests") ;;
  esac
  case "$f" in
    dev/*) dev_changed=1 ;;
  esac
  case "$f" in
    packages/tl-adapters/*|packages/tl-core/src/tl_core/confidentiality.py|*projectors/*) pg=1 ;;
  esac
done

for w in ${warns[@]+"${warns[@]}"}; do
  echo "$w"
done

devtests=0
if [ "$dev_changed" -eq 1 ] && [ -d dev/tests ]; then
  devtests=1
fi

# Test selection: dev/tools/test_map.py (file level, import graph; the always-set of confidentiality walks
# is globbed there on every run and no option here can remove it). `--paths` prints one path per line,
# always-set first; the single line `*` means the whole suite (no PATHS). tests/perf has its own step.
map_args=(--no-cache-write)
if [ "$dry" -eq 0 ]; then map_args=(); fi
map_out="$(python3 -I dev/tools/test_map.py "${map_args[@]}" --paths -- ${files[@]+"${files[@]}"})" || {
  echo "gate-changed: test_map failed" >&2
  exit 2
}
whole=0
test_paths=()
while IFS= read -r t; do
  if [ "$t" = "*" ]; then whole=1; continue; fi
  if [ -n "$t" ] && [ "$t" != "tests/perf" ]; then test_paths+=("$t"); fi
done <<<"$map_out"

heavy_note="heavy (slots tl-heavy.lock, tl-heavy.2.lock)"
heavy_dir="${TL_HEAVY_LOCK_DIR:-/tmp/claude-0}"
ruff_do() { uv run ruff check "$@" && uv run ruff format --check "$@"; }

if [ "$dry" -eq 1 ]; then
  echo "gate-changed: base $base_short ($base_note)"
  echo "changed: ${#files[@]} files, ${#py[@]} .py"
  if [ ${#py[@]} -gt 0 ]; then
    echo "plan ruff: ruff check, ruff format --check ${py[*]}"
    echo "plan pyright: ${py[*]}"
  else
    echo "plan ruff: skip (no changed .py files)"
    echo "plan pyright: skip (no changed .py files)"
  fi
  echo "plan commit: dev/commit-check.sh $base_short"
  if [ "$devtests" -eq 1 ]; then
    echo "plan devtests: bash dev/gate.sh dev/tests (light, no heavy slot)"
  else
    echo "plan devtests: skip (no dev/ change)"
  fi
  if [ "$whole" -eq 1 ]; then
    echo "plan tests: $heavy_note bash dev/gate.sh"
  elif [ ${#test_paths[@]} -gt 0 ]; then
    echo "plan tests: $heavy_note bash dev/gate.sh ${test_paths[*]}"
  else
    echo "plan tests: skip (no test paths)"
  fi
  python3 -I dev/tools/test_map.py --no-cache-write -- ${files[@]+"${files[@]}"} | sed 's/^/  /'

  if [ "$pg" -eq 1 ]; then
    echo "plan gate-pg: $heavy_note bash dev/gate.sh --postgres tests/confidentiality"
  else
    echo "plan gate-pg: skip (no adapter, confidentiality or projector path)"
  fi
  if [ -d tests/perf ]; then
    echo "plan perf: $heavy_note bash dev/gate.sh tests/perf"
  else
    echo "plan perf: skip (no tests/perf)"
  fi
  echo "gate: DRY-RUN"
  exit 0
fi

mkdir -p .gate "$heavy_dir"

# step_fail <step> <detail>: prints the step line, the first failing test lines, and gate: FAIL; exits 1.
step_fail() {
  echo "$1: FAIL $2"
  if [ -f ".gate/changed-$1.log" ]; then
    grep -E '^(FAILED|ERROR) ' ".gate/changed-$1.log" | head -n 20 | cut -c1-160 || true
  fi
  echo "gate: FAIL"
  exit 1
}

# run_heavy comes from dev/lib/heavy.sh (the same two slots dev/gate.sh uses).
# shellcheck source=lib/heavy.sh
. dev/lib/heavy.sh

if [ ${#py[@]} -gt 0 ]; then
  if ruff_do "${py[@]}" >".gate/changed-ruff.log" 2>&1; then
    echo "ruff: PASS ${#py[@]} files"
  else
    step_fail ruff "(see .gate/changed-ruff.log)"
  fi
  if uv run pyright "${py[@]}" >".gate/changed-pyright.log" 2>&1; then
    echo "pyright: PASS ${#py[@]} files"
  else
    step_fail pyright "(see .gate/changed-pyright.log)"
  fi
else
  echo "ruff: SKIP no changed .py files"
  echo "pyright: SKIP no changed .py files"
fi

if bash dev/commit-check.sh "$base_sha" >".gate/changed-commit.log" 2>&1; then
  echo "commit: PASS $base_short..HEAD"
else
  cat ".gate/changed-commit.log"
  step_fail commit "(model names above)"
fi

# run_gate <step> <heavy> <gate.sh arguments...>: heavy steps take a heavy slot, light ones run at once.
run_gate() {
  local name="$1" heavy="$2"; shift 2
  local rc=0
  if [ "$heavy" -eq 1 ]; then
    TL_GATE_LOCKED=1 run_heavy bash dev/gate.sh "$@" >".gate/changed-$name.log" 2>&1 || rc=$?
  else
    TL_GATE_LOCKED=1 bash dev/gate.sh "$@" >".gate/changed-$name.log" 2>&1 || rc=$?
  fi
  if [ "$rc" -eq 0 ]; then
    echo "$name: PASS $(grep -E '^part ' ".gate/changed-$name.log" | tail -n 1 | cut -c1-120 || true)"
  else
    step_fail "$name" "exit $rc (see .gate/changed-$name.log)"
  fi
}

if [ "$devtests" -eq 1 ]; then
  run_gate devtests 0 dev/tests
else
  echo "devtests: SKIP no dev/ change"
fi

if [ "$whole" -eq 1 ]; then
  run_gate tests 1
elif [ ${#test_paths[@]} -gt 0 ]; then
  run_gate tests 1 "${test_paths[@]}"
else
  echo "tests: SKIP no test paths"
fi

if [ "$pg" -eq 1 ]; then
  run_gate gate-pg 1 --postgres tests/confidentiality
else
  echo "gate-pg: SKIP no adapter, confidentiality or projector path"
fi

if [ -d tests/perf ]; then
  run_gate perf 1 tests/perf
else
  echo "perf: SKIP no tests/perf"
fi

echo "gate: PASS"
exit 0
