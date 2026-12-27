#!/usr/bin/env bash
# Demo for P2-RT1 (the eight clauses of the README "Demo", docs/tickets/P2-RT1/README.md "Demo"):
# `just demo P2-RT1`. Built on dev/demos/P2-MOD3.sh. The driver dev/demos/p2_rt1_demo.py comes in
# T5c; until it is merged, each clause fails with the shell's own error (expected).
#
# Clauses, each ending in a `PASS clause N: ...` line that is printed only after its check passed:
#   1  publish (driver publish): co.acme.routes@1.0.0; a route with a cycle, an unknown key, a key not
#      built yet or a bad `when` is refused with fixed texts;
#   2  a traveler on a concrete scope item (driver create): configuration recorded (route id, version,
#      hash, inputs, step list with reasons); the hold inspection exists and is linked;
#   3  offer the formwork, rebar and embed steps, accept, "my work today" lists them (driver offer);
#   4  record formwork by the web form and rebar from the QR card; the pour is not ready (driver record);
#   5  an internal account records the client hold result, a controller verifies it; the pour is ready
#      and recorded with m3 and form evidence (driver hold);
#   6  a doer and the assignee are refused; one word is refused; both words confirm (driver confirm);
#   7  the IWP earned percent moves by the confirmed weights only (driver credit);
#   8  hidden equals missing on every surface: a reader who may not read the scope item sees no traveler,
#      assignment, card or feed line, and the refusal matches a missing id (driver hidden).
#
# Driver: dev/demos/p2_rt1_demo.py <name>. Each call prints `ok ...` lines and a last line `RESULT <line>`;
# a miss exits 1. `CLAUSES="1 3"` (a space list, default all eight) runs only those clauses; a clause that
# is not in the list does not call its driver. Backends: `TL_DEMO_BACKENDS` (space list, default
# "sqlite postgres"); postgres is a throw-away database on TL_PG_URL (`just dev up`), dropped afterwards;
# an unreachable server is a failure, not a skip. The server runs in its own process group and is stopped
# on exit. Nothing is left behind. Exits non-zero (and prints DEMO FAILED) when any clause is not met.
#
# The seeded sections are the ledger's order up to and including `route` (T5a). People (password from
# P2_RT1_PASSWORD, read from a file, never from a command line): mokafor (admin), lhartmann (user),
# pnair (assignee), hsato (inspector), gwhitfield (read-only client). No agent account is needed.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
workdir="$(mktemp -d)"
server_pid=""
pg_url=""
t_start=$SECONDS
CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8}"
for c in $CLAUSES; do
  case "$c" in 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8) ;; *) echo "DEMO FAILED: CLAUSES holds '$c'; use numbers from 1 to 8" >&2; rmdir "$workdir"; exit 1 ;; esac
done
[ -n "${CLAUSES// /}" ] || { echo "DEMO FAILED: CLAUSES is empty" >&2; rmdir "$workdir"; exit 1; }
PROJECT=P200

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

export TL_ENV="${TL_ENV:-dev}"
export TL_PG_URL="${TL_PG_URL:-postgresql://postgres:postgres@localhost:5432/tl_test}"
export TL_OBJECT_ROOT="$workdir/objects"
export TL_SCHEMA_DIR=dev/data/demo-project-schema
export P2_RT1_WORKDIR="$workdir"
export P2_RT1_PASSWORD=p200-demo-pass
unset TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
tl() { quiet uv run tl "$@"; }
step() { printf '\n== %s\n' "$*"; }
fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
clause() { echo "PASS clause $1: $2"; }
want() { case " $CLAUSES " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
as() { # as NAME cmd...: run a command with that person's CLI session
  local who="$1"; shift
  TL_SESSION_FILE="$workdir/session-$who.json" "$@"
}
password_file() { printf '%s' "$2" > "$workdir/$1.pw"; } # the password goes to a file, never to a command line
free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
start_server() { # start_server LABEL: the API of `tl serve` on TL_DEMO_URL, in its own process group, waiting on /health
  TL_WEB=on setsid uv run tl serve --port "${TL_DEMO_URL##*:}" >"$workdir/server-$backend-$1.log" 2>&1 &
  server_pid=$!
  for _ in $(seq 1 150); do
    curl -fs "$TL_DEMO_URL/health" >/dev/null 2>&1 && break
    sleep 0.1
  done
  curl -fs "$TL_DEMO_URL/health" | grep -q '"status":"ok"' || { cat "$workdir/server-$backend-$1.log" >&2; fail "the server did not start ($1)"; }
}
driver() { # driver N SCRIPT MODE: the driver's checks are shown; its RESULT line is kept in $RESULT
  local n="$1" script="$2" mode="$3" out
  out="$(uv run python "dev/demos/$script" "$mode" 2>"$workdir/driver-$n.err")" || {
    printf '%s\n' "$out" | sed 's/^/  /' >&2
    grep -v 'UV_NATIVE_TLS' "$workdir/driver-$n.err" | sed 's/^/  /' >&2 || true
    fail "clause $n: $script $mode"
  }
  printf '%s\n' "$out" | sed 's/^/  /'
  RESULT="$(printf '%s\n' "$out" | sed -n 's/^RESULT //p' | tail -n 1)"
  [ -n "$RESULT" ] || fail "clause $n: the driver printed no RESULT line"
}

run_backend() {
  local backend="$1" port who out t0 g0 RESULT
  t0=$SECONDS
  step "[$backend] a new ledger: the P200 demo project (sections core, engineering, documents, correspondence, awp, schedule, constraints, release, materials, quality, permits, requisitions, scaffold, weekly, progress, route)"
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
  g0=$SECONDS
  out="$(quiet uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT" --sections core,engineering,documents,correspondence,awp,schedule,constraints,release,materials,quality,permits,requisitions,scaffold,weekly,progress,route)" \
    || fail "the generator"
  echo "$out" | grep -E '^(core|engineering|documents|correspondence|awp|schedule|constraints|release|materials|quality|permits|requisitions|scaffold|weekly|progress|route|total) ' | sed 's/^/  /'
  echo "  generator: $((SECONDS - g0)) s"

  step "[$backend] people: the five demo accounts sign in"
  for who in mokafor lhartmann pnair hsato gwhitfield; do
    password_file "$who" "$P2_RT1_PASSWORD"
    printf '%s' "$P2_RT1_PASSWORD" | as "$who" tl login "$who" --password-stdin >/dev/null || fail "sign in $who"
  done

  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_API_URL="$TL_DEMO_URL"
  start_server all

  if want 1; then
    step "[$backend] clause 1: publish the route package; the refused routes (driver publish)"
    driver 1 p2_rt1_demo.py publish
    clause 1 "$RESULT"
  fi
  if want 2; then
    step "[$backend] clause 2: a traveler on a concrete scope item, configuration and hold inspection (driver create)"
    driver 2 p2_rt1_demo.py create
    clause 2 "$RESULT"
  fi
  if want 3; then
    step "[$backend] clause 3: offer, accept, my work today (driver offer)"
    driver 3 p2_rt1_demo.py offer
    clause 3 "$RESULT"
  fi
  if want 4; then
    step "[$backend] clause 4: record by the web form and by the QR card; the pour is not ready (driver record)"
    driver 4 p2_rt1_demo.py record
    clause 4 "$RESULT"
  fi
  if want 5; then
    step "[$backend] clause 5: hold inspection verified, pour ready, pour recorded (driver hold)"
    driver 5 p2_rt1_demo.py hold
    clause 5 "$RESULT"
  fi
  if want 6; then
    step "[$backend] clause 6: doer and assignee refused, one word refused, both words confirm (driver confirm)"
    driver 6 p2_rt1_demo.py confirm
    clause 6 "$RESULT"
  fi
  if want 7; then
    step "[$backend] clause 7: IWP percent moves by confirmed weights only (driver credit)"
    driver 7 p2_rt1_demo.py credit
    clause 7 "$RESULT"
  fi
  if want 8; then
    step "[$backend] clause 8: hidden equals missing on every surface (driver hidden)"
    driver 8 p2_rt1_demo.py hidden
    clause 8 "$RESULT"
  fi
  stop_server

  echo "[$backend] clauses of $CLAUSES run in $((SECONDS - t0)) s"
  drop_pg
}

BACKENDS="${TL_DEMO_BACKENDS:-sqlite postgres}"
[ -n "${BACKENDS// /}" ] || { echo "DEMO FAILED: TL_DEMO_BACKENDS is empty" >&2; exit 1; }
for backend in $BACKENDS; do
  run_backend "$backend"
done

echo
echo "P2-RT1 demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES}; $((SECONDS - t_start)) s)"
