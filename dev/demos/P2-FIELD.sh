#!/usr/bin/env bash
# Demo for P2-FIELD (the ten clauses of the README "Demo", docs/tickets/P2-FIELD/README.md "Demo"):
# `just demo P2-FIELD`. Built on dev/demos/P2-RT1.sh. The driver dev/demos/p2_field_demo.py is the
# dispatcher; the clause code comes in T12 (p2_field_demo_a: bind, notice, stop), T13 (p2_field_demo_b:
# halt, thread, relay) and T14 (p2_field_demo_c: hidden, quiet, caps, feed). Until those modules are
# written, each clause fails with `RED <name>: driver module <module> is not written yet` (expected).
#
# Clauses, each ending in a `PASS clause N: ...` line that is printed only after its check passed,
# on each backend, on the fake SMS and the fake chat unless the clause says otherwise:
#   1  bind (driver bind): bind by code (wrong codes, agent and sim refused, admin cannot bind, no
#      address in events);
#   2  notice (driver notice): a punch notice by the preferred kind, the same notice in the web feed;
#   3  stop (driver stop): STOP, LEAVE, ARRET and the "Stop notices" press: one confirmation, then
#      silence, START reverses;
#   4  halt (driver halt): HALT: notices to lchen and mokafor, echo to rgarcia, Y or "Suspend" suspends,
#      repeats and stale confirms change nothing;
#   5  thread (driver thread): an addressed text lands in the record thread with via and the binding id;
#      YES, HALT, Y, STOP are not posted;
#   6  relay (driver relay): relay option B (off by default, project enables, opt-in, at most two
#      segments plus a link);
#   7  hidden (driver hidden): hidden equals missing;
#   8  quiet (driver quiet): quiet hours at 22:00 and 02:00 Toronto time, DST, per-record window,
#      daily cap;
#   9  caps (driver caps): caps, the 80 percent alert and the kill switch;
#  10  feed (driver feed): feed fallback for a failed send, a rate limit that waits on the injected
#      clock, and a block.
#
# Driver: dev/demos/p2_field_demo.py <name>. Each call prints `ok ...` lines and a last line `RESULT <line>`;
# a miss exits 1. `CLAUSES="1 3"` (a space list, default all ten) runs only those clauses; a clause that
# is not in the list does not call its driver. Backends: `TL_DEMO_BACKENDS` (space list, default
# "sqlite postgres"); postgres is a throw-away database on TL_PG_URL (`just dev up`), dropped afterwards;
# an unreachable server is a failure, not a skip. The server runs in its own process group and is stopped
# on exit. Nothing is left behind. Exits non-zero (and prints DEMO FAILED) when any clause is not met.
# The fake SMS and fake chat are switched on by TL_CHANNEL_FAKES=1 (dev flag only).
#
# The seeded sections are the ledger's order up to and including `channel` (see SECTIONS below).
# People (password from P2_FIELD_PASSWORD, read from a file, never from a command line): rgarcia (SMS),
# pnair (chat), lchen (both kinds; holds permits.suspend), mokafor (issued_by of the demo permits; chat),
# hsato (admin of the channel). The seed section `channel` creates rgarcia and lchen and the grants.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
workdir="$(mktemp -d)"
server_pid=""
pg_url=""
t_start=$SECONDS
CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9 10}"
for c in $CLAUSES; do
  case "$c" in 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10) ;; *) echo "DEMO FAILED: CLAUSES holds '$c'; use numbers from 1 to 10" >&2; rmdir "$workdir"; exit 1 ;; esac
done
[ -n "${CLAUSES// /}" ] || { echo "DEMO FAILED: CLAUSES is empty" >&2; rmdir "$workdir"; exit 1; }
PROJECT=P200
SECTIONS="core,engineering,documents,correspondence,awp,schedule,constraints,release,materials,quality,permits,requisitions,scaffold,weekly,progress,route,channel"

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
export TL_CHANNEL_FAKES=1
export P2_FIELD_WORKDIR="$workdir"
export P2_FIELD_PASSWORD=p200-demo-pass
unset TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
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
  step "[$backend] a new ledger: the P200 demo project (sections $SECTIONS)"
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
  out="$(quiet uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT" --sections "$SECTIONS")" \
    || fail "the generator"
  echo "$out" | grep -E '^(core|engineering|documents|correspondence|awp|schedule|constraints|release|materials|quality|permits|requisitions|scaffold|weekly|progress|route|channel|total) ' | sed 's/^/  /'
  echo "  generator: $((SECONDS - g0)) s"

  step "[$backend] people: the five demo accounts sign in"
  for who in rgarcia pnair lchen mokafor hsato; do
    password_file "$who" "$P2_FIELD_PASSWORD"
    printf '%s' "$P2_FIELD_PASSWORD" | as "$who" uv run tl login "$who" --password-stdin >/dev/null || fail "sign in $who"
  done

  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_API_URL="$TL_DEMO_URL"
  start_server all

  if want 1; then
    step "[$backend] clause 1: bind by code; wrong codes, agent and sim refused, no address in events (driver bind)"
    driver 1 p2_field_demo.py bind
    clause 1 "$RESULT"
  fi
  if want 2; then
    step "[$backend] clause 2: a punch notice by the preferred kind, and in the web feed (driver notice)"
    driver 2 p2_field_demo.py notice
    clause 2 "$RESULT"
  fi
  if want 3; then
    step "[$backend] clause 3: STOP, LEAVE, ARRET and the Stop notices press; START reverses (driver stop)"
    driver 3 p2_field_demo.py stop
    clause 3 "$RESULT"
  fi
  if want 4; then
    step "[$backend] clause 4: HALT notices, Y or Suspend suspends, repeats change nothing (driver halt)"
    driver 4 p2_field_demo.py halt
    clause 4 "$RESULT"
  fi
  if want 5; then
    step "[$backend] clause 5: an addressed text lands in the record thread; YES, HALT, Y, STOP are not posted (driver thread)"
    driver 5 p2_field_demo.py thread
    clause 5 "$RESULT"
  fi
  if want 6; then
    step "[$backend] clause 6: relay option B, off by default, opt-in, at most two segments plus a link (driver relay)"
    driver 6 p2_field_demo.py relay
    clause 6 "$RESULT"
  fi
  if want 7; then
    step "[$backend] clause 7: hidden equals missing (driver hidden)"
    driver 7 p2_field_demo.py hidden
    clause 7 "$RESULT"
  fi
  if want 8; then
    step "[$backend] clause 8: quiet hours at 22:00 and 02:00 Toronto time, DST, per-record window, daily cap (driver quiet)"
    driver 8 p2_field_demo.py quiet
    clause 8 "$RESULT"
  fi
  if want 9; then
    step "[$backend] clause 9: caps, the 80 percent alert and the kill switch (driver caps)"
    driver 9 p2_field_demo.py caps
    clause 9 "$RESULT"
  fi
  if want 10; then
    step "[$backend] clause 10: feed fallback, rate limit on the injected clock, and a block (driver feed)"
    driver 10 p2_field_demo.py feed
    clause 10 "$RESULT"
  fi
  stop_server

  echo "[$backend] clauses of $CLAUSES run in $((SECONDS - t0)) s"
  drop_pg
}

for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}; do
  run_backend "$backend"
done

echo
echo "P2-FIELD demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES}; $((SECONDS - t_start)) s)"
