#!/usr/bin/env bash
# Demo for P2-SCH2 (certified schedules and the read API): `just demo P2-SCH2`.
#
# The eight clauses (docs/tickets/P2-SCH2/README.md, "Demo"), each ending in a `PASS clause N: ...`
# line that is printed only after its check returned success:
#   1  refusals (a plain user, a snapshot not yet published, a kind not in the list, the same
#      snapshot and kind again); C1 (baseline) and C2 (update) certified by the document controller;
#   2  C3 (update) certified; status=current lists C1 and C3; status=all lists C2 past, superseded
#      by 3; C2's header and activities are byte-identical before and after;
#   3  as of a day between C2 and C3 the update in force is C2; before C1 the list is empty;
#   4  activities walked page by page (JSON and CSV agree, each row once); limit=5001 is a 422;
#   5  relationships walked the same way; a CSV text cell that starts with = gets an apostrophe;
#   6  twin world: other project, unknown schedule and unknown number give one byte-identical 404;
#      the agent token (it holds the word, an explicit grant) reads the same bytes as the reader
#      on all four routes, and an unknown schedule is the reader's 404;
#   7  `tl certified ls|show|activities|relationships` give the routes' rows;
#   8  the four MCP tools are registered; the agent reads the routes' rows with the word and is
#      refused on each tool without it (on another project); the reporting reader reads the same
#      rows through the routes.
# Clause 3's certifications are placed in process (the driver stamps C1, C2, C3 on three days,
# through the real command and its access check; the CLI stamps the wall clock). Clause 6 has no
# "no word" case over HTTP: every shipped role derives schedule.view, so no account can lack it;
# clause 8 makes it in process by emptying the agent's derived word, as the walk tests do.
#
# Backends: `TL_DEMO_BACKENDS` is a space-separated list, default "sqlite postgres". Both run every
# clause. Postgres is a throw-away database on TL_PG_URL (default
# postgresql://postgres:postgres@localhost:5432/tl_test, `just dev up`), dropped afterwards; an
# unreachable server is a failure, not a skip. The API is `tl serve` on a free loopback port over a
# temporary ledger, stopped afterwards. Nothing is left behind. Exits non-zero (and prints
# DEMO FAILED) when any clause is not met.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
workdir="$(mktemp -d)"
server_pid=""
pg_url=""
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

PROJECT=P123
P=(--project P123)
S=(--schedule MAIN)

export TL_ENV="${TL_ENV:-dev}"
export TL_PG_URL="${TL_PG_URL:-postgresql://postgres:postgres@localhost:5432/tl_test}"
export TL_OBJECT_ROOT="$workdir/objects"
export P2_SCH2_WORKDIR="$workdir"
export TL_LAKE_DIR="$workdir/lake"
unset TL_SCHEMA_DIR TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
tl() { quiet uv run tl "$@"; }
step() { printf '\n== %s\n' "$*"; }
fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
clause() { echo "PASS clause $1: $2"; }
driver() { # driver MODE [ARG...]: the checks that are not a `tl` command; their output is shown
  uv run python dev/demos/p2_sch2_demo.py "$@" 2>"$workdir/driver.err" \
    || { grep -v 'UV_NATIVE_TLS' "$workdir/driver.err" >&2; fail "a clause was not met: $*"; }
}
as() { # as NAME cmd...: run a command with that person's CLI session
  local who="$1"; shift
  TL_SESSION_FILE="$workdir/session-$who.json" "$@"
}
expect() { # expect TEXT OUTPUT: the output must contain the text
  case "$2" in *"$1"*) ;; *) echo "$2"; fail "expected to see: $1" ;; esac
}
refuse() { # refuse TEXT cmd...: the command must fail and say TEXT
  local text="$1" out; shift
  if out="$("$@" 2>&1)"; then echo "$out"; fail "this was accepted: $*"; fi
  echo "$out"; expect "$text" "$out"
}

run_backend() {
  local backend="$1" port api_url out
  step "[$backend] a new ledger, the people, the API on a free loopback port"
  drop_pg
  rm -rf "$workdir/objects" "$workdir/lake" "$workdir"/session-* "$workdir"/*.db "$workdir"/*.json "$workdir"/*.csv "$workdir"/*.txt "$workdir"/*.xer
  case "$backend" in
    sqlite) export TL_DB="$workdir/$backend.db" ;;
    postgres)
      pg_url="$(quiet uv run python dev/demos/p1_i0_demo.py pg-create)" || fail "Postgres is not reachable at TL_PG_URL (try: just dev up)"
      export TL_DB="$pg_url"
      ;;
    *) fail "unknown backend $backend" ;;
  esac
  tl init --dev 2>"$workdir/init.err" >/dev/null || { cat "$workdir/init.err" >&2; fail "tl init --dev"; }
  printf 'demo\n' | as demo tl login demo --password-stdin >/dev/null
  printf '%s\n' "a long passphrase for sue" | as demo tl admin user add sue --display-name "Sue" --role document_controller --password-stdin >/dev/null
  printf '%s\n' "a long passphrase for rob" | as demo tl admin user add rob --display-name "Rob" --password-stdin >/dev/null
  printf '%s\n' "a long passphrase for reader" | as demo tl admin user add reader --display-name "Reader" --password-stdin >/dev/null
  as demo tl admin user add triage --kind agent >/dev/null
  as demo tl admin roles grant triage --project P123 --module '*' --role user --reason "the demo agent may file proposals" >/dev/null
  for who in sue rob reader; do
    printf '%s\n' "a long passphrase for $who" | as "$who" tl login "$who" --password-stdin >/dev/null
  done

  port="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
  api_url="http://127.0.0.1:$port"
  export TL_API_URL="$api_url"
  setsid uv run tl serve --port "$port" >"$workdir/server-$backend.log" 2>&1 &
  server_pid=$!
  for _ in $(seq 1 150); do
    curl -fs "$api_url/health" >/dev/null 2>&1 && break
    sleep 0.1
  done
  curl -fs "$api_url/health" | grep -q '"status":"ok"' || {
    cat "$workdir/server-$backend.log" >&2
    fail "the server did not start"
  }
  echo "(serving $backend at $api_url)"
  printf 'demo\n' | as demo tl login demo --password-stdin >/dev/null
  TL_DEMO_AGENT_TOKEN="$(as demo tl admin token issue triage --label demo 2>/dev/null)"
  export TL_DEMO_AGENT_TOKEN
  case "$TL_DEMO_AGENT_TOKEN" in tla_*) ;; *) fail "no agent token was issued" ;; esac
  driver prepare "$workdir"

  step "[$backend] clause 1: a user uploads three updates; the worker builds them; the controller certifies 1 and 2"
  out="$(as demo tl xer define MAIN "${P[@]}" --name "Pipe rack schedule" --type current)"; echo "$out"
  expect "defined MAIN" "$out"
  for n in 1 2 3; do
    out="$(as rob tl xer upload "$workdir/update-$n.xer" "${P[@]}" "${S[@]}")"; echo "$out"
    expect "queued MAIN#$n" "$out"
  done
  out="$(as demo tl xer worker --once)"; echo "$out"
  out="$(as rob tl xer show "${P[@]}" "${S[@]}")"; echo "$out"
  expect "snapshot 3  Valid" "$out"
  as demo tl xer publish 1 "${P[@]}" "${S[@]}" >/dev/null
  as demo tl xer publish 2 "${P[@]}" "${S[@]}" >/dev/null
  refuse "forbidden" as rob tl certified certify 1 "${P[@]}" "${S[@]}" --kind baseline
  refuse "publish it first" as sue tl certified certify 3 "${P[@]}" "${S[@]}" --kind update
  refuse "kind must be one of" as sue tl certified certify 1 "${P[@]}" "${S[@]}" --kind handover
  driver certify 1 baseline 2026-12-01
  driver certify 2 update 2026-12-03
  refuse "already the current update certification" as sue tl certified certify 2 "${P[@]}" "${S[@]}" --kind update
  driver clause1
  driver c2-record "$workdir/c2-before.json"
  clause 1 "refusals hold; C1 (baseline) and C2 (update) certified by the document controller"

  step "[$backend] clause 2: C3 is certified; the list and the superseded C2 read back; C2 is unchanged"
  as demo tl xer publish 3 "${P[@]}" "${S[@]}" >/dev/null
  driver certify 3 update 2026-12-07
  driver c2-check "$workdir/c2-before.json"
  driver clause2
  clause 2 "status=current lists C1 and C3; status=all lists C2 past, superseded by 3; C2 byte-identical"

  step "[$backend] clause 3: as of a day, what was in force; before C1 an empty list"
  out="$(as rob tl certified ls "${P[@]}" --as-of 2026-11-30)"; echo "$out"
  expect "none" "$out"
  driver clause3
  clause 3 "as of 2026-12-05 the update in force is C2; before C1 the list is empty, not an error"

  step "[$backend] clause 4: the activities, every page by next_offset"
  driver clause4
  clause 4 "activities of C2 and C3 walked in full; JSON and CSV agree; limit=5001 is refused (422)"

  step "[$backend] clause 5: the relationships, every page; the CSV guard"
  driver clause5
  clause 5 "relationships of C2 and C3 walked in full; JSON and CSV agree; a leading = is guarded"

  step "[$backend] clause 6: the twin world and the agent"
  driver clause6
  clause 6 "other project, unknown schedule and unknown number give one byte-identical 404; the agent, holding the word, reads the same bytes as the reader on all four routes"

  step "[$backend] clause 7: the tl certified output is the routes' rows"
  as reader tl certified ls "${P[@]}" >"$workdir/cli-ls.txt"
  as reader tl certified show MAIN 3 "${P[@]}" >"$workdir/cli-show.txt"
  as reader tl certified activities MAIN 3 "${P[@]}" --format csv --all >"$workdir/cli-activities.csv"
  as reader tl certified relationships MAIN 3 "${P[@]}" --format csv --all >"$workdir/cli-relationships.csv"
  driver clause7 "$workdir/cli-ls.txt" "$workdir/cli-show.txt" "$workdir/cli-activities.csv" "$workdir/cli-relationships.csv"
  clause 7 "tl certified ls, show, activities and relationships give the routes' rows"

  step "[$backend] clause 8: the MCP tools read for the agent with the word, refuse it without; the reporting reader reads the routes"
  driver clause8
  clause 8 "agent with the word reads the routes' rows, agent without it refused, reporting reader reads"

  stop_server
  drop_pg
}

backends="${TL_DEMO_BACKENDS:-sqlite postgres}"
for backend in $backends; do
  run_backend "$backend"
done
echo "DEMO P2-SCH2 PASSED ($backends)"
