#!/usr/bin/env bash
# P2-CI T4b demo clause: gate part count before (the base gate, from git show) and now, and the refreshed durations file.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
root="$PWD"
base="${BASE:-p2/ci}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# the base gate, run from a scratch tree whose packages, tests and dev helpers are symlinks to this checkout
mkdir -p "$work/dev"
git show "$base:dev/gate.sh" >"$work/dev/gate.sh"
ln -s "$root/packages" "$work/packages"
ln -s "$root/tests" "$work/tests"
ln -s "$root/dev/tests" "$work/dev/tests"
ln -s "$root/dev/lib" "$work/dev/lib"

base_count="$(cd "$work" && bash dev/gate.sh --list-parts | wc -l)"
now_count="$(bash dev/gate.sh --list-parts | wc -l)"

seed=docs/reports/P2-CI/ci-durations.txt
longest="$(awk '!/^#/ && NF >= 3 && $3 == "h" { if ($2 + 0 > m) m = $2 + 0 } END { print m + 0 }' "$seed")"
over="$(awk '!/^#/ && NF >= 3 && $2 + 0 > 1500 { n++ } END { print n + 0 }' "$seed")"
estimates="$(awk '!/^#/ && NF >= 3 && $3 == "e" { n++ } END { print n + 0 }' "$seed")"

echo "ROW parts | $base_count | $now_count"
echo "ROW longest hosted part (s) | - | $longest"
echo "ROW parts over 1500 s in the file | - | $over"
echo "ROW estimate rows (e) | - | $estimates"
echo "PASS T4b"
