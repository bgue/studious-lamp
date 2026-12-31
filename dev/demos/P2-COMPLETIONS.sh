#!/usr/bin/env bash
# Demo for P2-COMPLETIONS, completions (docs/tickets/P2-COMPLETIONS/T2-demo-clauses-1-4.md and
# T4-demo-clauses-5-8.md, T7-demo-clauses-9-13.md): `just demo P2-COMPLETIONS`. Seven people signed
# in (one a commissioning signer the demo adds, one a viewer), one account disabled in clause 9 and one
# agent. Thirteen clauses, each ending in a `PASS clause N: ...` line that is printed only after its
# check passed:
#   1  publish co.acme.completions@1.0.0 and adopt it (API);
#   2  system 200 with 200-01 (CLI) and 200-02 (API); 13 tags join 200-01, one pump 200-02, refused for 200-01;
#   3  generate the ITR travelers of 200-01; a second run is refused (CLI);
#   4  the first pump's ITRs: submit, record, refuse the doers, refuse and confirm (API);
#   5  the holds of the turnover: 14 ITR steps confirmed, a refused ITR, a category A punch item and deficiency,
#      the walkdown step refused while linked (API, page);
#   6  the sign-off: the punch item cleared and verified, the deficiency closed, the walkdown refused and
#      recorded again, the confirm refusals by doer and sign word, the turnover complete (API, page);
#   7  the certificate page: who recorded and signed, changes after signing (page, API);
#   8  the agent's two proposals (MCP): a subsystem and its members, accepted by a person; the agent's
#      step command is refused (MCP, API);
#   9  the certificate of clause 6: covered counts and `no change`; `tl report completions` as a
#      viewer; refused without completions.view (page, CLI);
#  10  withdrawal refused without the sign word; rpatel withdraws with a reason (API, page);
#  11  a verified ITR sheet voided: the walkdown is refused and the page names the tag (API, page);
#  12  RedoItrs, generate, record, verify, walkdown, sign with the code; redo refused while signed;
#  13  co.acme.completions@1.1.0 with one changed pump question; a new pump ITR asks it (API, web).
#
# Drivers: dev/demos/p2_completions_demo.py <mode> (1 to 8), p2_completions_demo_b.py (9 to 13). `CLAUSES="1 2"` (a space list, default all) runs only
# those clauses; a later clause needs the earlier ones. Backends: `TL_DEMO_BACKENDS` (space list,
# default "sqlite postgres"); postgres is a throw-away database on TL_PG_URL (`just dev up`),
# dropped afterwards; an unreachable server is a failure, not a skip. The server runs in its own
# process group and is stopped on exit. Seeded: sections `core,engineering`. Nothing is left behind.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
workdir="$(mktemp -d)"
server_pid=""
pg_url=""
t_start=$SECONDS
CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9 10 11 12 13}"
for c in $CLAUSES; do
  case "$c" in [1-9]|1[0-3]) ;; *) echo "DEMO FAILED: CLAUSES holds '$c'; use 1 to 13" >&2; rmdir "$workdir"; exit 1 ;; esac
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
export P2_QUAL_WORKDIR="$workdir"
export P2_QUAL_PASSWORD=p200-demo-pass
unset TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
step() { printf '\n== %s\n' "$*"; }
fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
clause() { echo "PASS clause $1: $2"; } # clause N WHAT
want() { case " $CLAUSES " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
password_file() { printf '%s' "$2" > "$workdir/$1.pw"; } # the password goes to a file, never to a command line
free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
as() { # as NAME cmd...: run a command with that person's CLI session
  local who="$1"; shift
  TL_SESSION_FILE="$workdir/session-$who.json" "$@"
}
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
  local backend="$1" port who grant out t0 RESULT n=0 mode script
  t0=$SECONDS
  step "[$backend] a new ledger: the P200 demo project (sections core, engineering)"
  stop_server
  drop_pg
  rm -rf "$workdir/objects" "$workdir"/session-*.json "$workdir/state.json"
  case "$backend" in
    sqlite) export TL_DB="$workdir/$backend.db" ;;
    postgres)
      pg_url="$(quiet uv run python dev/demos/p1_i0_demo.py pg-create)" || fail "Postgres is not reachable at TL_PG_URL (try: just dev up)"
      export TL_DB="$pg_url"
      ;;
    *) fail "unknown backend $backend" ;;
  esac
  out="$(quiet uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT" --sections core,engineering)" \
    || fail "the generator"
  echo "$out" | grep -E '^(core|engineering|total) ' | sed 's/^/  /'

  step "[$backend] people: the demo accounts sign in; module roles"
  printf '%s' "$P2_QUAL_PASSWORD" >"$workdir/seed.pw"
  for who in mokafor lhartmann hsato cbrooks pnair rpatel gwhitfield; do
    # rpatel is not in the demo project: the administrator, signed in first, adds the account
    if [ "$who" = rpatel ]; then
      as mokafor quiet uv run tl admin user add rpatel --display-name "Riya Patel" --password-stdin \
        <"$workdir/seed.pw" >/dev/null || fail "the account rpatel"
    fi
    password_file "$who" "$P2_QUAL_PASSWORD"
    printf '%s' "$P2_QUAL_PASSWORD" | as "$who" quiet uv run tl login "$who" --password-stdin >/dev/null || fail "sign in $who"
  done
  # lhartmann, hsato, cbrooks and pnair: the route word; pnair: the completions word too;
  # hsato: the completions word (the signer of the certificate; it holds the sign-off word).
  # rpatel: the completions word only (withdraws the certificate in clause 10).
  for grant in lhartmann:route hsato:route cbrooks:route pnair:route pnair:completions hsato:completions rpatel:completions; do
    as mokafor quiet uv run tl admin roles grant "${grant%:*}" --project "$PROJECT" --module "${grant#*:}" --role superuser --reason demo \
      | sed 's/^/  /' || fail "the grant $grant"
  done
  as mokafor quiet uv run tl admin user add triage --display-name "Triage agent" --kind agent >/dev/null || fail "the agent account"
  as mokafor quiet uv run tl admin roles grant triage --project "$PROJECT" --module '*' --role user --reason demo >/dev/null || fail "the agent grant"
  P2_QUAL_AGENT_TOKEN="$(as mokafor quiet uv run tl admin token issue triage --label demo 2>/dev/null)" || fail "the agent token"
  export P2_QUAL_AGENT_TOKEN

  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_API_URL="$TL_DEMO_URL"
  start_server all

  for mode in publish systems generate itr holds sign certificate agent covered withdraw voided redo version; do
    n=$((n + 1))
    want "$n" || continue
    script=p2_completions_demo.py
    [ "$n" -le 8 ] || script=p2_completions_demo_b.py
    step "[$backend] clause $n (driver $mode)"
    driver "$n" "$script" "$mode"
    clause "$n" "$RESULT"
  done
  unset P2_QUAL_AGENT_TOKEN
  stop_server

  echo "[$backend] clauses of $CLAUSES run in $((SECONDS - t0)) s"
  drop_pg
}

for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}; do
  run_backend "$backend"
done

echo
echo "P2-COMPLETIONS demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES}; $((SECONDS - t_start)) s)"
