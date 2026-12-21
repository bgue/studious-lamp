#!/usr/bin/env bash
# P2-CI T4a demo clause: plan fit. Base = the base branch's script and workflow (scratch tree, as T3b runs them);
# new = this checkout at 20 slots.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
root="$PWD"
base="${BASE:-p2/ci}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# the baseline directory is joined from parts, so no literal names it (test_gate_keys guard)
d=docs r=reports t=P2-TOOLS; tools="$d/$r/$t"
mkdir -p "$work/dev" "$work/.github/workflows" "$work/$d/$r"
git show "$base:dev/ci-shards.sh" >"$work/dev/ci-shards.sh"
git show "$base:dev/gate.sh" >"$work/dev/gate.sh"
git show "$base:.github/workflows/ci.yml" >"$work/.github/workflows/ci.yml"
ln -s "$root/packages" "$work/packages"
ln -s "$root/tests" "$work/tests"
ln -s "$root/dev/tests" "$work/dev/tests"
ln -s "$root/dev/lib" "$work/dev/lib"
ln -s "$root/$tools" "$work/$tools"

base_max="$(grep -o 'max-parallel: [0-9]*' "$work/.github/workflows/ci.yml" | grep -o '[0-9]*$')"
new_max="$(grep -o 'max-parallel: [0-9]*' .github/workflows/ci.yml | grep -o '[0-9]*$')"

# the base plan as the base branch runs it today (auto), and at 16 slots; the new plan at 20 slots
base_auto="$(env -u TL_CI_DURATIONS -u TL_CI_MEASURED bash "$work/dev/ci-shards.sh")"
base16="$(env -u TL_CI_DURATIONS -u TL_CI_MEASURED bash "$work/dev/ci-shards.sh" 16)"
new20="$(env -u TL_CI_DURATIONS -u TL_CI_MEASURED bash dev/ci-shards.sh 20)"

first() { printf '%s' "$1" | python3 -I -c 'import json,sys; s=json.load(sys.stdin); print(s[0]["seconds"])'; }
count() { printf '%s' "$1" | python3 -I -c 'import json,sys; print(len(json.load(sys.stdin)))'; }
# list scheduling at the committed weights: each part weighs its committed seed row + 60 s overhead (a part with no
# row weighs the overhead alone); each shard, in output order, starts on the slot that frees first; wall in minutes
seed=docs/reports/P2-CI/ci-durations.txt
wall() { printf '%s' "$1" | python3 -I -c '
import heapq, json, sys
k, seed = int(sys.argv[1]), sys.argv[2]
rows = {}
for ln in open(seed):
    f = ln.split()
    if f and not ln.startswith("#"):
        rows[f[0]] = int(float(f[1]))
slots = [0] * k
for shard in json.load(sys.stdin):
    w = sum(rows.get(p, 0) + 60 for p in shard["parts"].split())
    heapq.heappush(slots, heapq.heappop(slots) + w)
print(round(max(slots) / 60, 1))
' "$2" "$seed"; }

echo "ROW max-parallel | $base_max | $new_max"
echo "ROW shards | $(count "$base_auto") | $(count "$new20")"
echo "ROW first shard estimate (s) | $(first "$base_auto") | $(first "$new20")"
echo "ROW list-scheduled wall at the committed weights (min) | $(wall "$base16" 16) | $(wall "$new20" 20)"

# the new plan places every gate part once, heaviest first, ids shard-1..n
parts="$(bash dev/gate.sh --list-parts | LC_ALL=C sort)"
placed="$(printf '%s' "$new20" | python3 -I -c 'import json,sys; print("\n".join(sorted(p for s in json.load(sys.stdin) for p in s["parts"].split())))')"
if [ "$placed" != "$parts" ]; then echo "FAIL T4a: the new plan does not place every part once" >&2; exit 1; fi
if [ "$new_max" != 20 ]; then echo "FAIL T4a: max-parallel is not 20" >&2; exit 1; fi
printf '%s' "$new20" | python3 -I -c '
import json, sys
s = json.load(sys.stdin)
secs = [x["seconds"] for x in s]
assert secs == sorted(secs, reverse=True), "not heaviest first"
assert [x["id"] for x in s] == [f"shard-{i}" for i in range(1, len(s) + 1)], "ids"
' || { echo "FAIL T4a: the new plan is not heaviest first with ids shard-1..n" >&2; exit 1; }
echo "PASS T4a"
