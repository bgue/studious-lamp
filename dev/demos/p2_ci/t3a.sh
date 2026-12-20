#!/usr/bin/env bash
# P2-CI T3a demo clause: the seed file, its coverage of the current gate parts, and the ok-key test.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."

seed=docs/reports/P2-CI/ci-durations.txt
rows="$(grep -cv '^#' "$seed" || true)"
echo "ROW seed rows | 0 | $rows"

hosted="$(grep -c ' h$' "$seed" || true)"
estimated="$(grep -c ' e$' "$seed" || true)"
echo "ROW measured / estimated | - | $hosted / $estimated"

current="$(bash dev/gate.sh --list-parts | LC_ALL=C sort)"
missing="$(comm -23 <(printf '%s\n' "$current") <(grep -v '^#' "$seed" | cut -d' ' -f1 | LC_ALL=C sort))"
without="$(printf '%s' "$missing" | grep -c . || true)"
echo "ROW parts without a row | - | $without"

if ! res="$(uv run pytest dev/tests/test_gate_keys.py::test_ci_durations_edits_change_no_key -q 2>&1)"; then
  echo "$res"
  echo "FAIL T3a: the ok-key test"
  exit 1
fi
echo "$res" | tail -n 1
echo "ROW ok-key on a durations edit | changes | unchanged"
echo "PASS T3a"
