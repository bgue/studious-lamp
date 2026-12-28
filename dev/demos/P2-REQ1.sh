#!/usr/bin/env bash
# Demo for P2-REQ1, material requisitions fulfilled from stock (the ten clauses of
# docs/tickets/P2-REQ1/README.md "Demo"): `just demo P2-REQ1`. Built: clauses 1 to 6, 8, 9 (its
# command part) and 10. A clause not built (7) is printed with its number as failing, and the
# script exits non-zero. A unit that builds a clause adds its function to the driver
# dev/demos/p2_req1_demo.py. Each clause runs on a new ledger of its own.
#
# Clauses, each ending in a `PASS clause N: ...` line that is printed only after its check passed:
#   1  FIFO across two lots; the requisition and the movement log show the picks (driver fifo);
#   2  partial fulfil and two lines of one item (driver partial);
#   3  own-package reservations first, another IWP's never (driver reservations);
#   4  unit and cost code refusals; consumables by cost code; no price or value (driver units);
#   5  shortage to a purchase need, and its refresh (driver purchase);
#   6  shortage to a PO line, the waive and the clear (driver poline);
#   7  the auto-constraint on the IWP (driver readiness);
#   8  hidden equals missing (driver hidden);
#   9  access words and agents; cancel after an issue refused (driver access);
#   10 rebuild and agreement of API, CLI and TUI (driver rebuild).
#
# `CLAUSES="1 3"` (a space list, default all ten) runs only those clauses. Backends:
# `TL_DEMO_BACKENDS` (space list, default "sqlite postgres"); postgres is a throw-away database on
# TL_PG_URL (`just dev up`), dropped afterwards; an unreachable server is a failure, not a skip.
# Every selected clause runs on every backend, then the script fails if any was not met.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9 10}"
MODES=(fifo partial reservations units purchase poline readiness hidden access rebuild)
for c in $CLAUSES; do
  case "$c" in 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10) ;; *) echo "DEMO FAILED: CLAUSES holds '$c'; use numbers from 1 to 10" >&2; exit 1 ;; esac
done
[ -n "${CLAUSES// /}" ] || { echo "DEMO FAILED: CLAUSES is empty" >&2; exit 1; }

workdir="$(mktemp -d)"
pg_url=""
failed=""

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
drop_pg() {
  [ -z "$pg_url" ] || quiet uv run python dev/demos/p1_i0_demo.py pg-drop "$pg_url" || true
  pg_url=""
}
trap 'drop_pg; rm -rf "$workdir"' EXIT

export TL_ENV="${TL_ENV:-dev}"
export TL_PG_URL="${TL_PG_URL:-postgresql://postgres:postgres@localhost:5432/tl_test}"
export TL_OBJECT_ROOT="$workdir/objects"
unset TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
step() { printf '\n== %s\n' "$*"; }

run_clause() { # run_clause BACKEND N: the driver's lines are shown; PASS only after its RESULT line
  local backend="$1" n="$2" out
  if out="$(quiet uv run python dev/demos/p2_req1_demo.py "${MODES[n - 1]}")"; then
    printf '%s\n' "$out" | sed 's/^/  /'
    echo "PASS clause $n: $(printf '%s\n' "$out" | sed -n 's/^RESULT //p' | tail -n 1)"
  else
    printf '%s\n' "$out" | sed 's/^/  /'
    failed="$failed $backend:$n"
  fi
}

run_backend() {
  local backend="$1" n
  for n in $CLAUSES; do
    step "[$backend] clause $n on a new ledger"
    drop_pg
    case "$backend" in
      sqlite) export TL_DB="$workdir/$backend-$n.db" ;;
      postgres)
        pg_url="$(quiet uv run python dev/demos/p1_i0_demo.py pg-create)" || fail "Postgres is not reachable at TL_PG_URL (try: just dev up)"
        export TL_DB="$pg_url"
        ;;
      *) fail "unknown backend $backend" ;;
    esac
    run_clause "$backend" "$n"
  done
  drop_pg
}

BACKENDS="${TL_DEMO_BACKENDS:-sqlite postgres}"
[ -n "${BACKENDS// /}" ] || { echo "DEMO FAILED: TL_DEMO_BACKENDS is empty" >&2; exit 1; }
for backend in $BACKENDS; do
  run_backend "$backend"
done

echo
[ -z "$failed" ] || fail "clauses not met (backend:clause):$failed"
echo "P2-REQ1 demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES})"
