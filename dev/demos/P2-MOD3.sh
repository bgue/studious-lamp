#!/usr/bin/env bash
# Demo for P2-MOD3 (the nine clauses of the plan's Demo, docs/tickets/P2-MOD3/README.md "Demo"):
# `just demo P2-MOD3`. Clause 9's web mirror needs T9b2 merged; a driver that is not merged yet fails
# its clause with the shell's own error (expected until T7b1 and T7b2 merge).
#
# Clauses, each ending in a `PASS clause N: ...` line that is printed only after its check passed:
#   1  labour requisition from a fragment (driver dev/demos/p2_mod3_demo.py labor): record, xref
#      columns, Viewpoint, Locations tab; the requisition rows have no photo field;
#   2  the same for material, general, punch (with a photo), RFI and inspection (driver others);
#   3  restricted model MDL-0002 with an internal target (driver refuse): a reader of both is refused
#      whole, ledger length unchanged, a reader of neither gets the refusal a missing model gets;
#   4  prefill (driver prefill): a reader of the scope's linked IWP gets it filled; a fragment with no
#      scope fills nothing;
#   5  an agent files propose_create_from_fragment as triage (driver/views agent), a person accepts;
#   6  the snapshot is re-encoded, kept on the Viewpoint, hidden with its model (driver views snapshot);
#   7  upload_missing and too_late refuse whole; a repeated key writes once (driver late);
#   8  attach-view replaces the xref (driver views attach);
#   9  navigation off by default, on a place lists the records a reader may see: off, then on, the
#      reverse read GET and the web mirror POST (driver views nav).
#
# Drivers: dev/demos/p2_mod3_demo.py (clauses 1, 2, 3, 4, 7) and dev/demos/p2_mod3_views.py (clauses
# 5, 6, 8, 9). Each prints `ok ...` lines and a last line `RESULT <line>`; a miss exits 1.
# `CLAUSES="1 3"` (a space list, default all nine) runs only those clauses; a clause that is not in the
# list does not call its driver. Backends: `TL_DEMO_BACKENDS` (space list, default "sqlite postgres");
# postgres is a throw-away database on TL_PG_URL (`just dev up`), dropped afterwards; an unreachable
# server is a failure, not a skip. The server runs in its own process group and is stopped on exit.
# Nothing is left behind. Exits non-zero (and prints DEMO FAILED) when any clause is not met.
#
# Viewer origin: the server is http://127.0.0.1:<port> and the viewer is http://localhost:<port2>.
# The public address for the signed links is https://tl.demo.example, written into a scratch copy of
# schema/settings/platform.yaml (TL_SETTINGS_PLATFORM_FILE); the shipped platform.yaml is never changed.
# People (password from P2_MOD3_PASSWORD, read from a file, never from a command line): mokafor
# (admin), ipetrov (document controller), lhartmann (user), gwhitfield (read-only client); the agent
# account triage.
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
PUBLIC_ADDRESS="https://tl.demo.example"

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
export P2_MOD3_WORKDIR="$workdir"
export P2_MOD3_PASSWORD=p200-demo-pass
unset TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN TL_WEB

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
  setsid uv run tl serve --port "${TL_DEMO_URL##*:}" >"$workdir/server-$backend-$1.log" 2>&1 &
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

# the scratch platform settings: only api.public_base_url differs (the awk block of P2-VP2.sh)
awk -v want="$PUBLIC_ADDRESS" '
  /key: api.public_base_url/ { found = 1 }
  found && /default:/ { sub(/default: ""/, "default: \"" want "\""); found = 0 }
  { print }' schema/settings/platform.yaml > "$workdir/platform.yaml"
grep -qF "default: \"$PUBLIC_ADDRESS\"" "$workdir/platform.yaml" || fail "the scratch platform settings did not take the address"
export TL_SETTINGS_PLATFORM_FILE="$workdir/platform.yaml"

run_backend() {
  local backend="$1" port viewer_addr who out t0 RESULT
  t0=$SECONDS
  step "[$backend] a new ledger: the P200 demo project (sections core, engineering, documents, awp, schedule, constraints, release, materials, quality, requisitions, models)"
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
  local g0=$SECONDS
  out="$(quiet uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT" --sections core,engineering,documents,awp,schedule,constraints,release,materials,quality,requisitions,models)" \
    || fail "the generator"
  echo "$out" | grep -E '^(core|engineering|documents|awp|schedule|constraints|release|materials|quality|requisitions|models|total) ' | sed 's/^/  /'
  echo "  generator: $((SECONDS - g0)) s"

  step "[$backend] people: four seeded accounts sign in; the agent account triage; the grants"
  for who in mokafor ipetrov lhartmann gwhitfield; do
    password_file "$who" "$P2_MOD3_PASSWORD"
    printf '%s' "$P2_MOD3_PASSWORD" | as "$who" tl login "$who" --password-stdin >/dev/null || fail "sign in $who"
  done
  as mokafor tl admin user add triage --kind agent >/dev/null || fail "the agent account triage"
  for who in ipetrov lhartmann; do
    as mokafor tl admin roles grant "$who" --project "$PROJECT" --module models --role user --reason demo >/dev/null \
      || fail "grant the models role to $who"
  done
  # the agent files in every module it may file in (runbook accounts-and-access, step 17: --module '*')
  as mokafor tl admin roles grant triage --project "$PROJECT" --module '*' --role user --reason "the demo agent may file proposals" >/dev/null \
    || fail "grant the agent the user role on P200"

  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_API_URL="$TL_DEMO_URL"
  viewer_addr="http://localhost:$(free_port)"

  if [ -n "$(for n in 1 2 3 4 5 6 7 8 9; do want "$n" && echo "$n"; done)" ]; then
    step "[$backend] the pane: viewer origin, company allowance, project flag (set before the start)"
    as mokafor tl config set viewer.origin "$viewer_addr" --company --reason demo --accept-risk >/dev/null || fail "set the viewer origin"
    as mokafor tl config set viewer.pane.allowed true --company --reason demo >/dev/null || fail "allow the pane for the company"
    as mokafor tl config set viewer.pane.enabled true --project "$PROJECT" --reason demo >/dev/null || fail "enable the pane for P200"
    export TL_LOCATOR=xref TL_WEB=on
    start_server xref
  fi

  if want 1; then
    step "[$backend] clause 1: labour requisition from a fragment (driver labor)"
    driver 1 p2_mod3_demo.py labor
    clause 1 "$RESULT"
  fi
  if want 2; then
    step "[$backend] clause 2: material, general, punch with a photo, RFI, inspection (driver others)"
    driver 2 p2_mod3_demo.py others
    clause 2 "$RESULT"
  fi
  if want 3; then
    step "[$backend] clause 3: restricted model, the three readers (driver refuse)"
    driver 3 p2_mod3_demo.py refuse
    clause 3 "$RESULT"
  fi
  if want 4; then
    step "[$backend] clause 4: prefill, the linked scope and the plain scope (driver prefill)"
    driver 4 p2_mod3_demo.py prefill
    clause 4 "$RESULT"
  fi
  if want 5; then
    step "[$backend] clause 5: an agent files, a person accepts (driver agent)"
    driver 5 p2_mod3_views.py agent
    clause 5 "$RESULT"
  fi
  if want 6; then
    step "[$backend] clause 6: the snapshot is re-encoded, kept on the Viewpoint, hidden with its model (driver snapshot)"
    driver 6 p2_mod3_views.py snapshot
    clause 6 "$RESULT"
  fi
  if want 7; then
    step "[$backend] clause 7: upload_missing and too_late refuse whole; a repeated key writes once (driver late)"
    driver 7 p2_mod3_demo.py late
    clause 7 "$RESULT"
  fi
  if want 8; then
    step "[$backend] clause 8: attach-view replaces the xref (driver attach)"
    driver 8 p2_mod3_views.py attach
    clause 8 "$RESULT"
  fi
  if want 9; then
    step "[$backend] clause 9: navigation off by default, then on; the reverse read and the web mirror (driver nav)"
    driver 9 p2_mod3_views.py nav
    clause 9 "$RESULT"
  fi
  stop_server

  echo "[$backend] clauses of $CLAUSES run in $((SECONDS - t0)) s"
  drop_pg
}

for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}; do
  run_backend "$backend"
done

echo
echo "P2-MOD3 demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES}; $((SECONDS - t_start)) s)"
