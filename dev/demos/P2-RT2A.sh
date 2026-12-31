#!/usr/bin/env bash
# Demo for P2-RT2A (clauses 1 to 7 of the increment's demo: a crew does work it cannot sign, the
# assignee's own answers and the start rules, a missed mark that waits for the window, and a traveler
# reconfigured to a new route version on the web):
# `just demo P2-RT2A`. Built on dev/demos/P2-RT1.sh. The drivers dev/demos/p2_rt2a_demo.py and
# dev/demos/p2_rt2a_demo_b.py and dev/demos/p2_rt2a_demo_c.py import the RT-1 drivers (p2_rt1_demo.py,
# p2_rt1_demo_b.py, p2_rt1_demo_c.py) and p2_rt1_world.py.
#
# Clauses, each ending in a `PASS clause N: ...` line that is printed only after its check passed:
#   1  a crew: mokafor forms it; lhartmann is refused (403); a member `agent:bot` and a from_day of
#      yesterday are refused (driver crew);
#   2  formwork and rebar offered to the crew; a member cannot accept; the foreman accepts; my work
#      lists both for a member; the member records both; a person who is not in the crew is refused
#      (driver offer);
#   3  the crew's work is not confirmed by the doer, a removed member or the foreman; the outsider
#      confirms the assignment; the IWP earned percent moves on the confirm only (driver sign);
#   4  decline frees the step (embeds to cbrooks, then to ipetrov); ipetrov counters and cannot
#      answer that counter; the offerer lhartmann accepts it: Accepted, the new window (driver negotiate);
#   5  a blocking start constraint holds the on-the-way (refused, nothing written); cleared; on the
#      way, on site, the step recorded, done; the outsider mokafor confirms; the earned percent is
#      higher (driver field);
#   6  missed waits for the window (a); missed by the assignee, or by someone who is not the offerer,
#      is refused (b); the offerer marks b missed; offered again from the page to odoyle, who accepts,
#      records and marks done; the old crew's confirm is refused and mokafor confirms (driver missed);
#   7  a traveler on route version 1 of co.acme.routes@1.0.0: the 1.1.0 edition is published and adopted;
#      mokafor's preview (Slump test added, Reinforcement changed); a stale delta hash is refused and
#      so is a fresh one from lhartmann, nothing written; mokafor applies: version 2 with the slump step;
#      the location is set on the web and shown (driver reconfigure);
#   8  an agent reads the travelers, assignments and crews at the lowest class and is refused the REST work
#      reads; it proposes a traveler, a step record, a location and an offer; people accept them, mokafor confirms
#      the step the agent proposed (driver agents, dev/demos/p2_rt2a_demo_d.py);
#   9  hidden equals missing for a crew's work, on a ledger of its own (section core and the 20 weld
#      travelers of the P2-REGISTER drivers): a restricted weld's traveler and assignments answer as
#      never made for every surface, lists lose exactly their rows, the disband says nothing of them
#      (driver hidden, dev/demos/p2_rt2a_demo_e.py).
#
# Drivers: dev/demos/p2_rt2a_demo.py <mode> (clauses 1 to 3), dev/demos/p2_rt2a_demo_b.py <mode>
# (4 to 6), dev/demos/p2_rt2a_demo_c.py <mode> (7), dev/demos/p2_rt2a_demo_d.py <mode> (8) and
# dev/demos/p2_rt2a_demo_e.py hidden (9). Each call prints `ok ...` lines and a last line `RESULT <line>`;
# a miss exits 1. `CLAUSES="1 3"` (a space list, default all nine) runs only those clauses; a clause that
# is not in the list does not call its driver. Backends: `TL_DEMO_BACKENDS` (space list, default
# "sqlite postgres"); postgres is a throw-away database on TL_PG_URL (`just dev up`), dropped afterwards;
# an unreachable server is a failure, not a skip. The server runs in its own process group and is stopped
# on exit. Nothing is left behind. Exits non-zero (and prints DEMO FAILED) when any clause is not met.
#
# The seeded sections are the ledger's order up to and including `route`. People (password from
# P2_RT1_PASSWORD, read from a file, never from a command line): mokafor (admin), lhartmann (user),
# pnair (foreman), cbrooks, ipetrov (crew members), odoyle (outsider), hsato (inspector; given assign
# role user by clause 6).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
workdir="$(mktemp -d)"
server_pid=""
pg_url=""
t_start=$SECONDS
CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9}"
for c in $CLAUSES; do
  case "$c" in 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9) ;; *) echo "DEMO FAILED: CLAUSES holds '$c'; use numbers from 1 to 9" >&2; rmdir "$workdir"; exit 1 ;; esac
done
[ -n "${CLAUSES// /}" ] || { echo "DEMO FAILED: CLAUSES is empty" >&2; rmdir "$workdir"; exit 1; }
PROJECT=P200
AGENT=scout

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
export P2_REGISTER_WORKDIR="$workdir"
export P2_REGISTER_PASSWORD=p200-demo-pass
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

new_db() { # new_db NAME: TL_DB of a new, empty ledger of this backend and an empty object root
  stop_server
  drop_pg
  rm -rf "$workdir/objects" "$workdir"/session-*.json
  case "$backend" in
    sqlite) export TL_DB="$workdir/$1.db" ;;
    postgres)
      pg_url="$(quiet uv run python dev/demos/p1_i0_demo.py pg-create)" || fail "Postgres is not reachable at TL_PG_URL (try: just dev up)"
      export TL_DB="$pg_url"
      ;;
    *) fail "unknown backend $backend" ;;
  esac
}
sign_in() { # sign_in NAME...: a CLI session for each
  local who
  for who in "$@"; do
    password_file "$who" "$P2_RT1_PASSWORD"
    printf '%s' "$P2_RT1_PASSWORD" | as "$who" tl login "$who" --password-stdin >/dev/null || fail "sign in $who"
  done
}
grant() { # grant NAME MODULE ROLE
  as mokafor quiet uv run tl admin roles grant "$1" --project "$PROJECT" --module "$2" --role "$3" --reason demo >/dev/null \
    || fail "the grant of $2 $3 to $1"
}
agent_account() { # the agent account and its token, made as P2-QUAL makes its agent
  as mokafor quiet uv run tl admin user add "$AGENT" --display-name "Scout agent" --kind agent >/dev/null || fail "the agent account"
  as mokafor quiet uv run tl admin roles grant "$AGENT" --project "$PROJECT" --module '*' --role user --reason demo >/dev/null || fail "the agent grant"
  P2_RT2A_AGENT_TOKEN="$(as mokafor quiet uv run tl admin token issue "$AGENT" --label demo 2>/dev/null)" || fail "the agent token"
  export P2_RT2A_AGENT_TOKEN
}
serve() { # serve LABEL: the API on a free port
  local port
  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_API_URL="$TL_DEMO_URL"
  start_server "$1"
}

run_clause_nine() { # a ledger of its own: section core and the weld travelers of P2-REGISTER
  local out who mode module RESULT
  step "[$backend] clause 9: a ledger of its own (section core); a restricted weld answers as one never made"
  new_db "$backend-nine"
  out="$(quiet uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT" --sections core)" \
    || fail "the generator"
  echo "$out" | grep -E '^(core|total) ' | sed 's/^/  /'
  # sign-ins and grants as P2-REGISTER makes them for its clauses 1 to 4
  sign_in mokafor lhartmann cbrooks hsato treyes pnair ipetrov odoyle
  for module in techreg route quality; do grant lhartmann "$module" superuser; done
  grant hsato route superuser
  agent_account
  serve nine
  step "[$backend] setup, not shown: the piping pack, the welds and their 20 travelers (P2-REGISTER drivers)"
  for mode in publish load travelers; do
    quiet uv run python dev/demos/p2_register_demo.py "$mode" >"$workdir/setup-$mode.out" \
      || { sed 's/^/  /' "$workdir/setup-$mode.out" >&2; fail "setup: p2_register_demo.py $mode"; }
  done
  # not before: the P2-REGISTER drivers run with the grants their own script makes. treyes, the
  # reader, gets no controller role; lhartmann gets assign so that the word does not answer for them
  for who in treyes pnair cbrooks odoyle ipetrov; do
    for module in route assign; do grant "$who" "$module" user; done
  done
  grant lhartmann assign superuser
  driver 9 p2_rt2a_demo_e.py hidden
  clause 9 "$RESULT"
  stop_server
  drop_pg
}

run_backend() {
  local backend="$1" t0
  t0=$SECONDS
  case " $CLAUSES " in *" "[1-8]" "*) run_clauses_to_eight ;; esac
  if want 9; then run_clause_nine; fi
  echo "[$backend] clauses of $CLAUSES run in $((SECONDS - t0)) s"
}

run_clauses_to_eight() { # clauses 1 to 8, on one ledger that is gone before clause 9 makes its own
  local port who out g0 RESULT
  step "[$backend] a new ledger: the P200 demo project (sections core, engineering, documents, correspondence, awp, schedule, constraints, release, materials, quality, permits, requisitions, scaffold, weekly, progress, route)"
  new_db "$backend"
  g0=$SECONDS
  out="$(quiet uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT" --sections core,engineering,documents,correspondence,awp,schedule,constraints,release,materials,quality,permits,requisitions,scaffold,weekly,progress,route)" \
    || fail "the generator"
  echo "$out" | grep -E '^(core|engineering|documents|correspondence|awp|schedule|constraints|release|materials|quality|permits|requisitions|scaffold|weekly|progress|route|total) ' | sed 's/^/  /'
  echo "  generator: $((SECONDS - g0)) s"

  step "[$backend] people: the six demo accounts sign in"
  for who in mokafor lhartmann pnair cbrooks ipetrov odoyle hsato; do
    password_file "$who" "$P2_RT1_PASSWORD"
    printf '%s' "$P2_RT1_PASSWORD" | as "$who" tl login "$who" --password-stdin >/dev/null || fail "sign in $who"
  done
  if want 8; then agent_account; fi

  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_API_URL="$TL_DEMO_URL"
  start_server all

  step "[$backend] setup, not shown: the route package is published and the working traveler exists (RT-1 drivers publish and create)"
  quiet uv run python dev/demos/p2_rt1_demo.py publish >/dev/null || fail "setup: the route package (publish)"
  quiet uv run python dev/demos/p2_rt1_demo.py create >/dev/null || fail "setup: the working traveler (create)"

  if want 1; then
    step "[$backend] clause 1: mokafor forms the crew; the refused changes (driver crew)"
    driver 1 p2_rt2a_demo.py crew
    clause 1 "$RESULT"
  fi
  if want 2; then
    step "[$backend] clause 2: offer to the crew, the foreman accepts, members record, an outsider is refused (driver offer)"
    driver 2 p2_rt2a_demo.py offer
    clause 2 "$RESULT"
  fi
  if want 3; then
    step "[$backend] clause 3: the crew's work is not signed by the doer or a removed member; the outsider confirms (driver sign)"
    driver 3 p2_rt2a_demo.py sign
    clause 3 "$RESULT"
  fi
  if want 4; then
    step "[$backend] clause 4: decline frees the step; a counter; the assignee cannot answer; the offerer accepts (driver negotiate)"
    driver 4 p2_rt2a_demo_b.py negotiate
    clause 4 "$RESULT"
  fi
  if want 5; then
    step "[$backend] clause 5: a start constraint holds the on-the-way; cleared; done; the outsider confirms (driver field)"
    driver 5 p2_rt2a_demo_b.py field
    clause 5 "$RESULT"
  fi
  if want 6; then
    step "[$backend] clause 6: missed waits for the window; refusals; the reassignment; the old crew cannot confirm (driver missed)"
    driver 6 p2_rt2a_demo_b.py missed
    clause 6 "$RESULT"
  fi
  if want 7; then
    step "[$backend] clause 7: a traveler reconfigured to version 2 on the web; a stale and a fresh hash refused; the location shown (driver reconfigure)"
    driver 7 p2_rt2a_demo_c.py reconfigure
    clause 7 "$RESULT"
  fi
  if want 8; then
    step "[$backend] clause 8: an agent reads at the lowest class, proposes; lhartmann accepts; mokafor confirms (driver agents)"
    # not before: clause 7 needs lhartmann without them. With them it is the doer rule that refuses the confirm
    for module in route assign; do
      as mokafor quiet uv run tl admin roles grant lhartmann --project "$PROJECT" --module "$module" --role superuser --reason demo >/dev/null || fail "the grant lhartmann $module"
    done
    driver 8 p2_rt2a_demo_d.py agents
    clause 8 "$RESULT"
  fi
  stop_server
  drop_pg
}

BACKENDS="${TL_DEMO_BACKENDS:-sqlite postgres}"
[ -n "${BACKENDS// /}" ] || { echo "DEMO FAILED: TL_DEMO_BACKENDS is empty" >&2; exit 1; }
for backend in $BACKENDS; do
  run_backend "$backend"
done

echo
echo "P2-RT2A demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES}; $((SECONDS - t_start)) s)"
