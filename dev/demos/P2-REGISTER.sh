#!/usr/bin/env bash
# Demo for P2-REGISTER, the technical register (design section 4,
# docs/build-spec/module-designs/technical-register.md): `just demo P2-REGISTER`.
#
# Clauses 1 to 5 (ticket P2-REGISTER-T11), 8 to 10 (T12a) and 6 (T12b), each ending in a
# `PASS clause N: ...` line that is printed only after its check passed. The numbers are the design's;
# the run order is 1, 2, 4, 3, 5, 8, 10, 9, 6: the revision of clause 3 must find the travelers of
# clause 4, clause 9 restricts an isometric, so it follows the clauses that count its welds, and
# clause 6 adds welds of its own, so it is last (it needs 1, 2 and 4 only).
#   1  publish (driver publish): the piping pack 1.0.0 publishes and P200 adopts it; three bad packs
#      are refused with their fixed texts;
#   2  import (driver load): lines, isos and welds by `tl techreg import`; a second plan is unchanged;
#   4  travelers (driver travelers): forms, checklist and pack 1.1.0; CreateTravelers under two lines;
#   3  revise (driver revise): the rev D weld list and what it flags;
#   5  record (driver record): the web record without a form refused, fit-up recorded from the web
#      page and weld by command, the flagged weld's new traveler with pwht behind the visual hold,
#      the scan cards. What slice 1 cannot do is printed as `KNOWN LIMIT: ...` lines.
#   8  report (driver report): `tl report technical-register`, one row per item;
#   10 ITP and roll-up (driver itp): fit-up and weld confirmed on 4 more welds; the line's roll-up;
#   9  hidden (driver hidden): an isometric is restricted; each surface answers treyes for it as
#      for a never-made id or key. The driver of 8 to 10 is dev/demos/p2_register_demo_b.py;
#   6  credit (driver dev/demos/p2_register_demo_c.py, with the credit legs of 2, 4 and 9): a weld
#      file with a scope_item column; the package's percent from confirmed welds by inch-dia and
#      route weight, worked out in the driver; a traveler or another item type on that scope item
#      is refused; the percent is the same for every reader with a restricted member.
#
# Driver: dev/demos/p2_register_demo.py <name>. Each call prints `ok ...` lines and a last line
# `RESULT <line>`; a miss exits 1. `CLAUSES="1 2"` (a space list, default all) runs only those
# clauses; a later clause needs the earlier ones of the run order. Backends: `TL_DEMO_BACKENDS`
# (space list, default "sqlite postgres"); postgres is a throw-away database on TL_PG_URL
# (`just dev up`), dropped afterwards; an unreachable server is a failure, not a skip. The server runs
# in its own process group and is stopped on exit. Nothing is left behind.
#
# Seeded: section `core` only; never `techreg`, whose 2,000 welds would show as removed in each weld
# plan. People (password from P2_REGISTER_PASSWORD, read from a file, never from a command line):
# mokafor (admin), lhartmann (grants below: techreg, route and quality controller), cbrooks
# (foreman), hsato (quality inspector; route controller by grant, to confirm steps), treyes.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
workdir="$(mktemp -d)"
server_pid=""
pg_url=""
t_start=$SECONDS
CLAUSES="${CLAUSES:-1 2 3 4 5 6 8 9 10}"
for c in $CLAUSES; do
  case "$c" in 1 | 2 | 3 | 4 | 5 | 6 | 8 | 9 | 10) ;; *) echo "DEMO FAILED: CLAUSES holds '$c'; use 1 to 6, 8, 9, 10" >&2; rmdir "$workdir"; exit 1 ;; esac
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
export P2_REGISTER_WORKDIR="$workdir"
export P2_REGISTER_PASSWORD=p200-demo-pass
unset TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
step() { printf '\n== %s\n' "$*"; }
fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
clause() { echo "PASS clause $1: $2"; } # clause N WHAT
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
driver() { # driver N SCRIPT MODE: the driver's checks are shown; the RESULT line is kept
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
  local backend="$1" port who out t0 RESULT
  t0=$SECONDS
  step "[$backend] a new ledger: the P200 demo project (section core)"
  stop_server
  drop_pg
  rm -rf "$workdir/objects" "$workdir"/session-*.json
  case "$backend" in
    sqlite) export TL_DB="$workdir/$backend.db" ;;
    postgres)
      pg_url="$(quiet uv run python dev/demos/p1_i0_demo.py pg-create)" || fail "Postgres is not reachable at TL_PG_URL (try: just dev up)"
      export TL_DB="$pg_url"
      ;;
    *) fail "unknown backend $backend" ;;
  esac
  out="$(quiet uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT" --sections core)" \
    || fail "the generator"
  echo "$out" | grep -E '^(core|total) ' | sed 's/^/  /'

  step "[$backend] people: the demo accounts sign in; lhartmann and hsato get the controller roles"
  for who in mokafor lhartmann cbrooks hsato treyes; do
    password_file "$who" "$P2_REGISTER_PASSWORD"
    printf '%s' "$P2_REGISTER_PASSWORD" | as "$who" quiet uv run tl login "$who" --password-stdin >/dev/null || fail "sign in $who"
  done
  for module in techreg route quality; do
    as mokafor quiet uv run tl admin roles grant lhartmann --project "$PROJECT" --module "$module" --role superuser --reason demo \
      | sed 's/^/  /' || fail "the grant of $module"
  done
  as mokafor quiet uv run tl admin roles grant hsato --project "$PROJECT" --module route --role superuser --reason demo \
    | sed 's/^/  /' || fail "the grant of route to hsato"

  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_API_URL="$TL_DEMO_URL"
  start_server all

  if want 1; then
    step "[$backend] clause 1: publish and adopt the piping pack; the refused packs (driver publish)"
    driver 1 p2_register_demo.py publish
    clause 1 "$RESULT"
  fi
  if want 2; then
    step "[$backend] clause 2: import lines, isos and welds (driver load)"
    driver 2 p2_register_demo.py load
    clause 2 "$RESULT"
  fi
  if want 4; then
    step "[$backend] clause 4: forms, checklist, pack 1.1.0 and the travelers (driver travelers)"
    driver 4 p2_register_demo.py travelers
    clause 4 "$RESULT"
  fi
  if want 3; then
    step "[$backend] clause 3: the rev D weld list (driver revise)"
    driver 3 p2_register_demo.py revise
    clause 3 "$RESULT"
  fi
  if want 5; then
    step "[$backend] clause 5: step evidence, new traveler and visual hold, scan cards (driver record)"
    driver 5 p2_register_demo.py record
    clause 5 "$RESULT"
  fi
  if want 8; then
    step "[$backend] clause 8: the technical register report (driver report)"
    driver 8 p2_register_demo_b.py report
    clause 8 "$RESULT"
  fi
  if want 10; then
    step "[$backend] clause 10: the inspection and test plan and the line's roll-up (driver itp)"
    driver 10 p2_register_demo_b.py itp
    clause 10 "$RESULT"
  fi
  if want 9; then
    step "[$backend] clause 9: a restricted isometric answers as one never made (driver hidden)"
    # treyes reads with the export word (techreg) and the words of the other doors compared; a
    # module grant raises no clearance. The agent holds an explicit grant and is still refused.
    password_file ipetrov "$P2_REGISTER_PASSWORD"
    printf '%s' "$P2_REGISTER_PASSWORD" | as ipetrov quiet uv run tl login ipetrov --password-stdin >/dev/null || fail "sign in ipetrov"
    for module in techreg route quality qr; do
      as mokafor quiet uv run tl admin roles grant treyes --project "$PROJECT" --module "$module" --role superuser --reason demo \
        | sed 's/^/  /' || fail "the grant of $module to treyes"
    done
    as mokafor quiet uv run tl admin user add triage --display-name "Triage agent" --kind agent >/dev/null || fail "the agent account"
    as mokafor quiet uv run tl admin roles grant triage --project "$PROJECT" --module '*' --role user --reason demo >/dev/null || fail "the agent grant"
    P2_REGISTER_AGENT_TOKEN="$(as mokafor quiet uv run tl admin token issue triage --label demo 2>/dev/null)" || fail "the agent token"
    export P2_REGISTER_AGENT_TOKEN
    driver 9 p2_register_demo_b.py hidden
    unset P2_REGISTER_AGENT_TOKEN
    clause 9 "$RESULT"
  fi
  if want 6; then
    step "[$backend] clause 2, credit leg: the weld scope item and a weld file that names it (driver scope)"
    driver 2 p2_register_demo_c.py scope
    clause "2 (credit leg)" "$RESULT"
    step "[$backend] clause 6: the package's earned percent from confirmed welds (driver credit)"
    driver 6 p2_register_demo_c.py credit
    clause 6 "$RESULT"
    step "[$backend] clause 4, credit leg: one credit path per scope item (driver refuse)"
    driver 4 p2_register_demo_c.py refuse
    clause "4 (credit leg)" "$RESULT"
    step "[$backend] clause 9, credit leg: a restricted member and the package's reads (driver restricted)"
    driver 9 p2_register_demo_c.py restricted
    clause "9 (credit leg)" "$RESULT"
  fi
  stop_server

  echo "[$backend] clauses of $CLAUSES run in $((SECONDS - t0)) s"
  drop_pg
}

for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}; do
  run_backend "$backend"
done

echo
echo "P2-REGISTER demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES}; $((SECONDS - t_start)) s)"
