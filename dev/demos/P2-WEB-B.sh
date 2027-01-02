#!/usr/bin/env bash
# Demo for P2-WEB increment B, the office pages (docs/tickets/P2-WEB/B/README.md, section "Demo";
# ticket B-S1): `just demo P2-WEB-B`.
#
# Each clause ends in a `PASS clause N: ...` line that is printed only after its check passed:
#   1  an agent's proposal is listed with its summary and no Accept or Reject; one on a restricted
#      record is in no row, no count and no panel of a plain reader;
#   2  the weeks page shows the open week, its commitments and PPC;
#   3  a controller sees a Commercial item with value and time bar; a plain reader the empty
#      register and a 404 panel;
#   4  a sent form is listed and its answers read; others' drafts and restricted forms are absent;
#   5  the tag list opens a tag's record page;
#   6  the look-ahead lists the activities of a picked schedule with their IWPs;
#   7  a plain user commits IWPs and judges them, a controller closes the week, a stale form is
#      refused;
#   8  today links the six office pages.
#
# Driver: dev/demos/p2_web_b_demo.py <clause>. `CLAUSES="3"` (a space list, default all) runs only
# those clauses; each builds what it needs. A clause that fails does not stop the others; the run
# then exits 1. Backends: `TL_DEMO_BACKENDS` (default "sqlite postgres"); postgres is a throw-away
# database on TL_PG_URL, dropped afterwards; an unreachable server is a failure, not a skip. The
# server runs in its own process group and is stopped on exit. Nothing is left behind.
#
# One world: the generated demo project P200 (all sections) and `tl serve` with the web on.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
workdir="$(mktemp -d)"
server_pid=""
pg_url=""
t_start=$SECONDS
CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8}"
for c in $CLAUSES; do
  case "$c" in [1-8]) ;; *) echo "DEMO FAILED: CLAUSES holds '$c'; use 1 to 8" >&2; rmdir "$workdir"; exit 1 ;; esac
done
[ -n "${CLAUSES// /}" ] || { echo "DEMO FAILED: CLAUSES is empty" >&2; rmdir "$workdir"; exit 1; }
PROJECT=P200
failed=""

stop_group() { # stop a process group started with setsid
  local pid="$1"
  [ -n "$pid" ] || return 0
  kill -TERM -- "-$pid" 2>/dev/null || true
  sleep 0.2
  kill -KILL -- "-$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
}
stop_server() {
  stop_group "$server_pid"
  server_pid=""
}
drop_pg() {
  [ -z "$pg_url" ] || quiet uv run python dev/demos/p1_i0_demo.py pg-drop "$pg_url" || true
  pg_url=""
}
trap 'stop_server; drop_pg; rm -rf "$workdir"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

export TL_ENV="${TL_ENV:-dev}"
export TL_PG_URL="${TL_PG_URL:-postgresql://postgres:postgres@localhost:5432/tl_test}"
export TL_OBJECT_ROOT="$workdir/objects"
export TL_SCHEMA_DIR=dev/data/demo-project-schema
# the driver reuses the World of p2_web_a_demo.py, which reads this name
export P2_WEB_A_PASSWORD=p200-demo-pass # demo data only; dev/seed/demo_project/core.py PASSWORD
unset TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
step() { printf '\n== %s\n' "$*"; }
fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
clause() { echo "PASS clause $1: $2"; } # clause N WHAT
free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
start_server() { # start_server LABEL: `tl serve` with the web on TL_DEMO_URL, in its own process group, waiting on /health
  TL_WEB=on TL_PROJECT="$PROJECT" setsid uv run tl serve --port "${TL_DEMO_URL##*:}" >"$workdir/server-$backend-$1.log" 2>&1 &
  server_pid=$!
  for _ in $(seq 1 150); do
    curl -fs "$TL_DEMO_URL/health" >/dev/null 2>&1 && break
    sleep 0.1
  done
  curl -fs "$TL_DEMO_URL/health" | grep -q '"status":"ok"' || { cat "$workdir/server-$backend-$1.log" >&2; fail "the server did not start ($1)"; }
}
driver() { # driver N: the driver's checks are shown; a miss is reported and the run goes on
  local n="$1" out status=0 result
  out="$(uv run python dev/demos/p2_web_b_demo.py "$n" 2>"$workdir/driver-$n.err")" || status=$?
  [ -z "$out" ] || printf '%s\n' "$out" | sed 's/^/  /'
  result="$(printf '%s\n' "$out" | sed -n 's/^RESULT //p' | tail -n 1)"
  if [ "$status" -eq 0 ] && [ -n "$result" ]; then
    clause "$n" "$result"
    return 0
  fi
  grep -v 'UV_NATIVE_TLS' "$workdir/driver-$n.err" | sed 's/^/  /' >&2 || true
  echo "DEMO FAILED: clause $n [$backend]: $(grep -E '^FAIL |Error' "$workdir/driver-$n.err" | tail -n 1)" >&2
  failed="$failed $backend:$n"
}

run_backend() {
  local backend="$1" port out t0 n
  t0=$SECONDS
  step "[$backend] a new ledger: the P200 demo project"
  stop_server
  drop_pg
  rm -rf "$workdir/objects"
  case "$backend" in
    sqlite) export TL_DB="$workdir/$backend.db" ;;
    postgres)
      pg_url="$(quiet uv run python dev/demos/p1_i0_demo.py pg-create)" || fail "Postgres is not reachable at TL_PG_URL (try: just dev up)"
      export TL_DB="$pg_url"
      ;;
    *) fail "unknown backend $backend" ;;
  esac
  out="$(quiet uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT")" \
    || fail "the generator"
  echo "$out" | grep -E '^total ' | sed 's/^/  /'

  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  start_server all

  for n in $CLAUSES; do
    step "[$backend] clause $n"
    driver "$n"
  done
  stop_server

  echo "[$backend] clauses $CLAUSES run in $((SECONDS - t0)) s"
  drop_pg
}

for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}; do
  run_backend "$backend"
done

echo
[ -z "$failed" ] || fail "failing:$failed ($((SECONDS - t_start)) s)"
echo "P2-WEB-B demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES}; $((SECONDS - t_start)) s)"
