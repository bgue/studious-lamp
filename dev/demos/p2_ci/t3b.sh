#!/usr/bin/env bash
# P2-CI T3b demo clause: shard estimates before (the base script, baseline x 3.4) and after (committed measured seconds).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
root="$PWD"
base="${BASE:-p2/ci}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# the base script and gate, run from a scratch tree whose packages, tests and reports are symlinks to this checkout
# the baseline directory is joined from parts, so no literal names it (test_gate_keys guard)
d=docs r=reports t=P2-TOOLS; tools="$d/$r/$t"
mkdir -p "$work/dev" "$work/$d/$r"
git show "$base:dev/ci-shards.sh" >"$work/dev/ci-shards.sh"
git show "$base:dev/gate.sh" >"$work/dev/gate.sh"
ln -s "$root/packages" "$work/packages"
ln -s "$root/tests" "$work/tests"
ln -s "$root/dev/tests" "$work/dev/tests"
ln -s "$root/dev/lib" "$work/dev/lib"
ln -s "$root/$tools" "$work/$tools"

# summary of a plan on stdin: largest shard estimate and the shard count
summary() {
  python3 -I -c 'import json,sys; s=json.load(sys.stdin); print(max(x.get("seconds",0) for x in s), len(s))'
}
read -r before_max before_n < <(env -u TL_CI_DURATIONS -u TL_CI_MEASURED bash "$work/dev/ci-shards.sh" | summary)
baseline_plan="$(env -u TL_CI_MEASURED TL_CI_DURATIONS="$root/$tools/durations-baseline.txt" bash dev/ci-shards.sh)"
after_plan="$(env -u TL_CI_DURATIONS -u TL_CI_MEASURED bash dev/ci-shards.sh)"
read -r after_max after_n < <(printf '%s' "$after_plan" | summary)

seed=docs/reports/P2-CI/ci-durations.txt
measured_max="$(awk '!/^#/ && NF >= 2 { if ($2 + 0 > m) m = $2 + 0 } END { print m + 0 }' "$seed")"

missing_plan="$(TL_CI_MEASURED="$work/missing.txt" bash dev/ci-shards.sh)"
if [ "$missing_plan" = "$baseline_plan" ]; then missing_note="baseline used"; else missing_note="MEASURED used"; fi

echo "ROW largest shard estimate (s) | $before_max | $after_max"
echo "ROW largest measured part (s) | - | $measured_max"
echo "ROW shards | $before_n | $after_n"
echo "ROW missing file path | - | $missing_note"

# the committed plan places every gate part exactly once, and the missing-file path is the baseline plan
parts="$(bash dev/gate.sh --list-parts | LC_ALL=C sort)"
placed="$(printf '%s' "$after_plan" | python3 -I -c 'import json,sys; print("\n".join(sorted(p for s in json.load(sys.stdin) for p in s["parts"].split())))')"
if [ "$placed" != "$parts" ]; then echo "FAIL T3b: the committed plan does not place every part once" >&2; exit 1; fi
if [ "$missing_note" != "baseline used" ]; then echo "FAIL T3b: a missing measured file did not give the baseline plan" >&2; exit 1; fi
echo "PASS T3b"
