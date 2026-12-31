#!/usr/bin/env bash
# Demo for P2-SITEFORMS (the ten clauses of the README "Demo", docs/tickets/P2-SITEFORMS/ "Demo"):
# `just demo P2-SITEFORMS`. Built on dev/demos/P2-FIELD.sh. The driver dev/demos/p2_siteforms_demo.py is the
# dispatcher; the clause code comes in the units that own each clause (p2_siteforms_c01_define ... p2_siteforms_c10_cost).
# Until those modules are written, each clause fails with `RED <name>: driver module <module> is not written yet`
# (expected, as P2-FIELD-T01). The seed section `siteforms` is added by ticket T0b, so the generator step is red too.
#
# Clauses, each ending in a `PASS clause N: ...` line that is printed only after its driver call passed,
# on each backend, on the fake SMS and the fake chat (message legs use the injected clock):
#   1  define (driver define): a format 3 template is pasted, problems are listed by field id, the administrator
#      publishes it, a code `PTW` and a choice label `Stop work` on a message template are refused;
#   2  kinds (driver kinds): a permit kind is data: `co.throughline.permits@1.0.0` lists six kinds, the stage
#      forms are read-only, `co.acme.permits@1.1.0` adds `roof_access`, a pack naming an unknown flag is refused;
#   3  distribute (driver distribute): `daily-prestart` to `role:foreman`, each shift, due 06:30, web and message,
#      numbered `P200-PSC-0001`, the "form due" text at 06:30;
#   4  lookup (driver lookup): a scaffold key on a restricted IWP and a missing key are refused with the same
#      text, a readable scaffold is accepted, a re-classed one shows `not available`;
#   5  permit (driver permit): a permit by text end to end (request, approve, issue on the web, sign-on in chat,
#      hand-back, close);
#   6  confirm (driver confirm): confirm guards (wrong codes, a bare `Y`, a redelivered `YES`, idle 30 minutes,
#      `that changed`, web link for issue forms);
#   7  stop (driver stop): `STOP` and `HALT` win inside a fill;
#   8  hidden (driver hidden): hidden equals missing (same line, same length, no fill row, no event, same 404
#      bytes, equal counts);
#   9  webonly (driver webonly): web-only forms (signature, `answer_class: restricted` cannot list `message`);
#  10  cost (driver cost): cost (the hard stop gives one line with the web link; every prompt and reply is metered).
#
# Driver: dev/demos/p2_siteforms_demo.py <name>. Each call prints `ok ...` lines and a last line `RESULT <line>`;
# a miss exits 1. `CLAUSES="1 3"` (a space list, default all ten) runs only those clauses; a clause that
# is not in the list does not call its driver. Backends: `TL_DEMO_BACKENDS` (space list, default
# "sqlite postgres"); postgres is a throw-away database on TL_PG_URL (`just dev up`), dropped afterwards;
# an unreachable server is a failure, not a skip. The server runs in its own process group and is stopped
# on exit. Nothing is left behind. Exits non-zero (and prints DEMO FAILED) when any clause is not met.
# The fake SMS and fake chat are switched on by TL_CHANNEL_FAKES=1 (dev flag only).
#
# The seeded sections are the ledger order as P2-FIELD lists it (it omits `models`), then `siteforms` (see SECTIONS below).
# People (password from P2_SITEFORMS_PASSWORD, read from a file, never from a command line): jdoe (author),
# lhartmann (controller: forms.distribute on P200), rgarcia (SMS foreman), cbrooks (web
# foreman), pnair (chat worker), lchen (approver), mokafor (permit authority; administrator: publishes company templates). The seed section `siteforms`
# (T0b) creates jdoe; the others are roster people (`core`, `channel` sections).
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
SECTIONS="core,engineering,documents,correspondence,awp,schedule,constraints,release,materials,quality,permits,requisitions,scaffold,weekly,progress,route,forms,channel,siteforms"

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
export P2_SITEFORMS_WORKDIR="$workdir"
export P2_SITEFORMS_PASSWORD=p200-demo-pass
# the P2-FIELD world every driver builds reads these two names
export P2_FIELD_WORKDIR="$P2_SITEFORMS_WORKDIR"
export P2_FIELD_PASSWORD="$P2_SITEFORMS_PASSWORD"
unset TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
tl() { quiet uv run tl "$@"; } # `just` does not put .venv/bin on PATH; the `as` helper calls tl by name (as P2-FORMS.sh)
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
  echo "$out" | grep -E '^(core|engineering|documents|correspondence|awp|schedule|constraints|release|materials|quality|permits|requisitions|scaffold|weekly|progress|route|forms|channel|siteforms|total) ' | sed 's/^/  /'
  echo "  generator: $((SECONDS - g0)) s"

  step "[$backend] people: the seven demo accounts sign in"
  for who in jdoe lhartmann rgarcia cbrooks pnair lchen mokafor; do
    password_file "$who" "$P2_SITEFORMS_PASSWORD"
    printf '%s' "$P2_SITEFORMS_PASSWORD" | as "$who" uv run tl login "$who" --password-stdin >/dev/null || fail "sign in $who"
  done

  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_API_URL="$TL_DEMO_URL"
  start_server all

  if want 1; then
    step "[$backend] clause 1: a format 3 template, problems by field id, publish, refused codes (driver define)"
    driver 1 p2_siteforms_demo.py define
    clause 1 "$RESULT"
  fi
  if want 2; then
    step "[$backend] clause 2: a permit kind is data; stage forms read-only; an unknown flag refused (driver kinds)"
    driver 2 p2_siteforms_demo.py kinds
    clause 2 "$RESULT"
  fi
  if want 3; then
    step "[$backend] clause 3: distribute and fill on a phone; numbered P200-PSC-0001; the form due text at 06:30 (driver distribute)"
    driver 3 p2_siteforms_demo.py distribute
    clause 3 "$RESULT"
  fi
  if want 4; then
    step "[$backend] clause 4: lookup of a scaffold key; restricted and missing refused alike; re-classed not available (driver lookup)"
    driver 4 p2_siteforms_demo.py lookup
    clause 4 "$RESULT"
  fi
  if want 5; then
    step "[$backend] clause 5: a permit by text end to end: request, approve, issue, sign-on, hand-back, close (driver permit)"
    driver 5 p2_siteforms_demo.py permit
    clause 5 "$RESULT"
  fi
  if want 6; then
    step "[$backend] clause 6: confirm guards: wrong codes, bare Y, redelivered YES, idle 30 minutes, that changed (driver confirm)"
    driver 6 p2_siteforms_demo.py confirm
    clause 6 "$RESULT"
  fi
  if want 7; then
    step "[$backend] clause 7: STOP and HALT win inside a fill (driver stop)"
    driver 7 p2_siteforms_demo.py stop
    clause 7 "$RESULT"
  fi
  if want 8; then
    step "[$backend] clause 8: hidden equals missing (driver hidden)"
    driver 8 p2_siteforms_demo.py hidden
    clause 8 "$RESULT"
  fi
  if want 9; then
    step "[$backend] clause 9: web-only forms; answer_class restricted cannot list message (driver webonly)"
    driver 9 p2_siteforms_demo.py webonly
    clause 9 "$RESULT"
  fi
  if want 10; then
    step "[$backend] clause 10: the hard stop gives one line with the web link; every prompt and reply is metered (driver cost)"
    driver 10 p2_siteforms_demo.py cost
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
echo "P2-SITEFORMS demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES}; $((SECONDS - t_start)) s)"
