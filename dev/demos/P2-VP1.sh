#!/usr/bin/env bash
# Demo for P2-VP1 (the create UI of the web client, S1 clauses 1 to 3, over HTTP): `just demo P2-VP1`.
#
# Clauses, each ending in a PASS line, once on SQLite and once on Postgres, over HTTP with curl and a
# cookie jar against a real server on a free loopback port:
#   1  the requisition log and the work-order log for a plain user (amy): 200, the eight region ids in
#      order, the seeded keys and states present; the rows match `tl req ls` and `tl wo ls`;
#   2  a hidden requisition (raised for a restricted IWP) is absent for amy and present for the admin
#      (ada); its key answers amy with the generic 404 page;
#   3  POST .../new/RaiseRequisition/form without X-CSRF-Token is 403 csrf_refused; with the token, and
#      with a variant that is no CREATE_UI row (nosuch), it is the generic 404 page; an unknown project
#      is the same page byte for byte; no event was written (the event count is equal before and after).
#  4  uma raises a labour requisition in the web and sees it in the log: the button on the log, the form's
#      fields, the submit (a posted requester=rob is ignored) answering `<label>: done` with HX-Refresh, one
#      Requisition.Raised event more, the subject in the log and in `tl req ls` with uma as requester; a headcount of 0 answers a
#      status line `! ` and writes no event.
#
# Seeding: no module declares a class source for an IWP in a real ledger yet, so a restricted IWP is
# modelled the way the API and web tests do: a small class table in the ledger and a `ConfidentialSource`
# that names it, installed in the server process by a launcher written to the work directory (the server
# is the same `tl_api.main.main` that `tl serve` calls). Nothing in the repository changes for it.
#
# Backends: `TL_DEMO_BACKENDS` is a space-separated list, default "sqlite postgres". Postgres is a
# throw-away database on TL_PG_URL (default postgresql://postgres:postgres@localhost:5432/tl_test,
# `just dev up`), dropped afterwards; an unreachable server is a failure, not a skip. The server runs in
# its own process group and is stopped on exit. Nothing is left behind.
# Exits non-zero (and prints DEMO FAILED) when any clause is not met.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
workdir="$(mktemp -d)"
server_pid=""
pg_url=""
stop_server() { # the server has its own process group (setsid): stop the whole group
  [ -n "$server_pid" ] || return 0
  kill -TERM -- "-$server_pid" 2>/dev/null || true
  for _ in $(seq 1 50); do
    curl -fs "${TL_DEMO_URL:-http://127.0.0.1:1}/health" >/dev/null 2>&1 || break
    sleep 0.1
  done
  kill -KILL -- "-$server_pid" 2>/dev/null || true
  wait "$server_pid" 2>/dev/null || true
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
unset TL_SCHEMA_DIR TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

STANDARDS=schema/fixtures/standards/co.acme.standards@1.0.0.yaml
AWP_STANDARDS=schema/fixtures/standards/co.acme.awp@1.0.0.yaml
IWP_LOW=P123-IWP-PIP-0001
IWP_HIDDEN=P123-IWP-PIP-0002
# The region ids of a log in page order (log.html and its includes); log-open is conditional: not compared.
REGION_IDS='id="log-crumb" id="log-filter" id="log-body" id="log-table" id="log-panel" id="log-actions" id="log-keys" id="log-status"'

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
tl() { quiet uv run tl "$@"; }
step() { printf '\n== %s\n' "$*"; }
fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
as() { # as NAME cmd...: run a command with that person's CLI session
  local who="$1"; shift
  TL_SESSION_FILE="$workdir/session-$who.json" "$@"
}
password_file() { printf '%s' "$2" > "$workdir/$1.pw"; } # the password goes to a file, never to a command line
fetch() { # fetch JAR NAME METHOD PATH [curl options]: status in $code; body and headers in $workdir/NAME.*
  local jar="$1" name="$2" method="$3" path="$4"
  shift 4
  code="$(curl -s -b "$jar" -o "$workdir/$name.body" -D "$workdir/$name.head" -w '%{http_code}' -X "$method" "$@" "$TL_DEMO_URL$path")"
}
expect_code() { [ "$1" = "$2" ] || fail "$3: expected HTTP $2, got $1"; }
has() { grep -q -- "$2" "$1" || fail "$3"; } # has FILE PATTERN MESSAGE
lacks() { ! grep -q -- "$2" "$1" || fail "$3"; }
rows() { grep -o 'data-number="[^"]*"' "$1" | sed 's/^data-number="//; s/"$//'; }
csrf_of() { sed -n 's/.*csrf-token" content="\([^"]*\)".*/\1/p' "$1" | head -1; }
region_ids_of() { grep -o 'id="[a-z-]*"' "$1" | grep -v '^id="log-open"$' | paste -sd' ' -; }
sign_in() { # sign_in JAR NAME: a web sign-in; the cookie goes into JAR
  code="$(curl -s -H "Origin: $TL_DEMO_URL" -c "$1" -o "$workdir/$2.body" -D "$workdir/$2.head" -w '%{http_code}' \
    --data-urlencode "username=$2" --data-urlencode "password@$workdir/$2.pw" \
    "$TL_DEMO_URL/web/sign-in")"
}
event_count() { TL_DEMO_MODE=count uv run python "$workdir/driver.py" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
raised_count() { TL_DEMO_MODE=raised uv run python "$workdir/driver.py" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }

# The driver: `count` prints the number of events; `classes` writes the class table that makes the second
# IWP restricted. The launcher: the server of `tl serve` with that class table installed as a source.
cat > "$workdir/driver.py" <<'PY'
import os
import sys

from sqlalchemy import text
from tl_adapters.db import as_target, open_uow

target = as_target(os.environ["TL_DB"])
mode = os.environ["TL_DEMO_MODE"]
TABLE = "p2vp1_demo_class"
if mode == "count":
    with open_uow(target, readonly=True) as uow:
        print(uow.conn().execute(text("SELECT COUNT(*) FROM events")).scalar_one())
elif mode == "raised":
    with open_uow(target, readonly=True) as uow:
        print(uow.conn().execute(text(
            "SELECT COUNT(*) FROM events WHERE event_type = 'Requisition.Raised'")).scalar_one())
elif mode == "classes":
    hidden = os.environ["TL_DEMO_HIDDEN_IWP"]
    with open_uow(target) as uow:
        conn = uow.conn()
        conn.execute(text(f"CREATE TABLE {TABLE} (id TEXT PRIMARY KEY, cls TEXT)"))
        rows = conn.execute(
            text("SELECT id, key FROM cur_core_record WHERE type = 'awp.IWP'")
        ).all()
        for record_id, key in rows:
            cls = "restricted" if key == hidden else "internal"
            conn.execute(
                text(f"INSERT INTO {TABLE} (id, cls) VALUES (:i, :c)"), {"i": str(record_id), "c": cls}
            )
        print(f"classes written for {len(rows)} IWPs")
else:
    sys.exit(f"unknown mode {mode}")
PY
cat > "$workdir/launcher.py" <<'PY'
import sys

from tl_api import main as api_main
from tl_core import confidentiality as cf
from tl_core import modules as tl_modules
from tl_core.modules import ConfidentialSource

source = ConfidentialSource(
    record_types=frozenset({"awp.IWP"}), table="p2vp1_demo_class", id_column="id", class_column="cls"
)
original = tl_modules.confidential_sources
cf.confidential_sources = lambda: [*original(), source]  # type: ignore[attr-defined]
sys.exit(api_main.main(sys.argv[1:]))
PY

run_backend() {
  local backend="$1" port out low_one low_two hidden before after csrf
  step "[$backend] a new ledger: an admin (ada), a superuser (sue), two requisition users (uma, rob), a plain user (amy)"
  stop_server
  drop_pg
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
  printf '%s\n' "a long passphrase for ada" | as demo tl admin user add ada --display-name "Ada" --role admin --password-stdin >/dev/null
  for who in sue uma rob amy; do
    printf '%s\n' "a long passphrase for $who" | as demo tl admin user add "$who" --display-name "$who" --password-stdin >/dev/null
    password_file "$who" "a long passphrase for $who"
  done
  password_file ada "a long passphrase for ada"
  for who in ada sue uma rob amy; do
    printf '%s\n' "a long passphrase for $who" | as "$who" tl login "$who" --password-stdin >/dev/null
  done
  as ada tl admin roles grant sue --project P123 --module requisitions --role superuser --reason demo >/dev/null
  as ada tl admin roles grant uma --project P123 --module requisitions --role user --reason demo >/dev/null
  as ada tl admin roles grant rob --project P123 --module requisitions --role user --reason demo >/dev/null

  step "[$backend] seed: two IWPs, three labour requisitions (one approved into a work order, one for the second IWP)"
  as ada tl standards load "$STANDARDS" >/dev/null
  as ada tl standards load "$AWP_STANDARDS" >/dev/null
  out="$(as ada tl awp iwp create --project P123 --discipline PIP --title "Pipe rack spools, level 1")"
  echo "$out" | grep -q "$IWP_LOW" || fail "the first IWP is not $IWP_LOW: $out"
  out="$(as ada tl awp iwp create --project P123 --discipline PIP --title "Pipe rack spools, level 2")"
  echo "$out" | grep -q "$IWP_HIDDEN" || fail "the second IWP is not $IWP_HIDDEN: $out"
  out="$(as uma tl req raise-labor --project P123 --subject "Pipefitters wave one" --craft Pipefitter --headcount 6 \
    --start 2026-11-02 --end 2026-11-13 --for "$IWP_LOW")"
  low_one="$(echo "$out" | awk '/^raised/ {print $2}')"
  [ -n "$low_one" ] || fail "no key for the first requisition: $out"
  out="$(as rob tl req raise-labor --project P123 --subject "Welders wave one" --craft Welder --headcount 4 \
    --start 2026-11-09 --end 2026-11-20 --for "$IWP_LOW")"
  low_two="$(echo "$out" | awk '/^raised/ {print $2}')"
  [ -n "$low_two" ] || fail "no key for the second requisition: $out"
  as sue tl req approve "$low_one" --project P123 >/dev/null
  out="$(as ada tl req raise-labor --project P123 --subject "Riggers for the level 2 lift" --craft Rigger --headcount 3 \
    --start 2026-11-16 --end 2026-11-27 --for "$IWP_HIDDEN")"
  hidden="$(echo "$out" | awk '/^raised/ {print $2}')"
  [ -n "$hidden" ] || fail "no key for the third requisition: $out"
  # the class table goes in after the seed, as the API and web tests do: the second IWP is restricted
  TL_DEMO_MODE=classes TL_DEMO_HIDDEN_IWP="$IWP_HIDDEN" quiet uv run python "$workdir/driver.py"

  step "[$backend] the server on a free loopback port, waiting on /health"
  port="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_TOKENS="$workdir/tokens-$backend.json"
  setsid uv run python "$workdir/launcher.py" --db "$TL_DB" --tokens "$TL_TOKENS" --host 127.0.0.1 --port "$port" \
    >"$workdir/server-$backend.log" 2>&1 &
  server_pid=$!
  for _ in $(seq 1 150); do
    curl -fs "$TL_DEMO_URL/health" >/dev/null 2>&1 && break
    sleep 0.1
  done
  curl -fs "$TL_DEMO_URL/health" | grep -q '"status":"ok"' || {
    cat "$workdir/server-$backend.log" >&2
    fail "the server did not start"
  }
  echo "(serving $backend at $TL_DEMO_URL)"
  sign_in "$workdir/jar-amy" amy
  expect_code "$code" 303 "the amy sign-in"
  sign_in "$workdir/jar-ada" ada
  expect_code "$code" 303 "the ada sign-in"

  step "[$backend] clause 1: the requisition log and the work-order log for amy, against tl req ls and tl wo ls"
  fetch "$workdir/jar-amy" req-log GET /web/p/P123/requisitions
  expect_code "$code" 200 "the requisition log"
  [ "$(region_ids_of "$workdir/req-log.body")" = "$REGION_IDS" ] || fail "the requisition log region ids are: $(region_ids_of "$workdir/req-log.body")"
  has "$workdir/req-log.body" "data-number=\"$low_one\"" "the log lacks $low_one"
  has "$workdir/req-log.body" "data-number=\"$low_two\"" "the log lacks $low_two"
  has "$workdir/req-log.body" "Approved" "the log shows no approved requisition"
  has "$workdir/req-log.body" "Requested" "the log shows no requested requisition"
  # the CLI process holds no class source for an IWP (only the server does, see the header), so its list
  # is whole: it matches the web list for ada exactly, and the web list for amy once the hidden key is out
  as ada tl req ls --project P123 --limit 100 | awk '/^P123-REQ-/ {print $1}' > "$workdir/cli-req.txt"
  fetch "$workdir/jar-ada" ada-req-log GET /web/p/P123/requisitions
  expect_code "$code" 200 "the requisition log for ada"
  rows "$workdir/ada-req-log.body" > "$workdir/web-req-ada.txt"
  [ -s "$workdir/web-req-ada.txt" ] || fail "the requisition log has no rows"
  diff "$workdir/cli-req.txt" "$workdir/web-req-ada.txt" >/dev/null || fail "the requisition rows differ from tl req ls"
  rows "$workdir/req-log.body" > "$workdir/web-req.txt"
  grep -v -x -- "$hidden" "$workdir/cli-req.txt" | diff - "$workdir/web-req.txt" >/dev/null || fail "amy's rows differ from tl req ls"
  fetch "$workdir/jar-amy" wo-log GET /web/p/P123/work-orders
  expect_code "$code" 200 "the work-order log"
  [ "$(region_ids_of "$workdir/wo-log.body")" = "$REGION_IDS" ] || fail "the work-order log region ids are: $(region_ids_of "$workdir/wo-log.body")"
  has "$workdir/wo-log.body" "data-number=\"P123-WO-0001\"" "the log lacks P123-WO-0001"
  as amy tl wo ls --project P123 --limit 100 | awk '/^P123-WO-/ {print $1}' > "$workdir/cli-wo.txt"
  rows "$workdir/wo-log.body" > "$workdir/web-wo.txt"
  [ -s "$workdir/web-wo.txt" ] || fail "the work-order log has no rows"
  diff "$workdir/cli-wo.txt" "$workdir/web-wo.txt" >/dev/null || fail "the work-order rows differ from tl wo ls"
  echo "PASS clause 1"

  step "[$backend] clause 2: the hidden requisition ($hidden): absent for amy, present for ada, 404 page by key"
  lacks "$workdir/req-log.body" "$hidden" "the hidden requisition is listed for amy"
  lacks "$workdir/req-log.body" "Riggers" "the subject of the hidden requisition is shown to amy"
  has "$workdir/ada-req-log.body" "data-number=\"$hidden\"" "the hidden requisition is not listed for ada"
  fetch "$workdir/jar-amy" amy-hidden GET "/web/p/P123/requisitions/panel/$hidden"
  expect_code "$code" 404 "the hidden requisition for amy"
  has "$workdir/amy-hidden.body" "<title>Not found" "the hidden requisition does not answer with the generic 404 page"
  fetch "$workdir/jar-amy" amy-missing GET "/web/p/P123/requisitions/panel/P123-REQ-LAB-9999"
  expect_code "$code" 404 "a requisition that never existed"
  cmp -s "$workdir/amy-hidden.body" "$workdir/amy-missing.body" || fail "the hidden key and a missing key answer differently"
  echo "PASS clause 2"

  step "[$backend] clause 3: a create POST without the token, with it (a variant that is no row), an unknown project; no event written"
  csrf="$(csrf_of "$workdir/req-log.body")"
  [ -n "$csrf" ] || fail "the page carries no CSRF token"
  before="$(event_count)"
  fetch "$workdir/jar-amy" no-token POST /web/p/P123/new/RaiseRequisition/form -H "Origin: $TL_DEMO_URL" -d variant=labor
  expect_code "$code" 403 "the create form without X-CSRF-Token"
  has "$workdir/no-token.body" '"csrf_refused"' "the refusal is not csrf_refused"
  fetch "$workdir/jar-amy" no-token-submit POST /web/p/P123/new/RaiseRequisition -H "Origin: $TL_DEMO_URL" -d variant=labor
  expect_code "$code" 403 "the create submit without X-CSRF-Token"
  has "$workdir/no-token-submit.body" '"csrf_refused"' "the submit refusal is not csrf_refused"
  fetch "$workdir/jar-amy" no-row POST /web/p/P123/new/RaiseRequisition/form -H "Origin: $TL_DEMO_URL" -H "X-CSRF-Token: $csrf" -d variant=nosuch
  expect_code "$code" 404 "the create form with the token and no CREATE_UI row"
  has "$workdir/no-row.body" "<title>Not found" "no CREATE_UI row does not answer the generic 404 page"
  fetch "$workdir/jar-amy" no-row-submit POST /web/p/P123/new/RaiseRequisition -H "Origin: $TL_DEMO_URL" -H "X-CSRF-Token: $csrf" \
    -d variant=nosuch -d subject=Nothing
  expect_code "$code" 404 "the create submit with the token and no CREATE_UI row"
  fetch "$workdir/jar-amy" no-project POST /web/p/-no-such-project/new/RaiseRequisition/form -H "Origin: $TL_DEMO_URL" -H "X-CSRF-Token: $csrf" -d variant=nosuch
  expect_code "$code" 404 "the create form of an unknown project"
  cmp -s "$workdir/no-row.body" "$workdir/no-project.body" || fail "an unknown project answers differently from a missing CREATE_UI row"
  after="$(event_count)"
  [ "$before" = "$after" ] || fail "events were written: $before before, $after after"
  echo "PASS clause 3"

  step "[$backend] clause 4: uma raises a labour requisition in the web and sees it in the log"
  subject="Pipefitters wave four"
  sign_in "$workdir/jar-uma" uma
  expect_code "$code" 303 "the uma sign-in"
  fetch "$workdir/jar-uma" uma-log GET /web/p/P123/requisitions
  expect_code "$code" 200 "the requisition log for uma"
  has "$workdir/uma-log.body" "New Raise a labour requisition" "the log offers no labour button"
  csrf="$(csrf_of "$workdir/uma-log.body")"
  [ -n "$csrf" ] || fail "the page carries no CSRF token"
  fetch "$workdir/jar-uma" uma-form POST /web/p/P123/new/RaiseRequisition/form -H "Origin: $TL_DEMO_URL" \
    -H "X-CSRF-Token: $csrf" -d variant=labor
  expect_code "$code" 200 "the labour form"
  has "$workdir/uma-form.body" "f-subject" "the labour form has no subject field"
  has "$workdir/uma-form.body" "f-headcount" "the labour form has no headcount field"
  has "$workdir/uma-form.body" "f-for_record_id" "the labour form has no for field"
  before="$(raised_count)"
  fetch "$workdir/jar-uma" uma-raise POST /web/p/P123/new/RaiseRequisition -H "Origin: $TL_DEMO_URL" \
    -H "X-CSRF-Token: $csrf" -d variant=labor --data-urlencode "subject=$subject" -d craft=Pipefitter \
    -d headcount=2 -d start_date=2026-12-01 -d end_date=2026-12-04 -d priority=normal \
    -d for_record_id="$IWP_LOW" -d requester=rob
  expect_code "$code" 200 "the labour submit"
  # header names are case-insensitive (RFC 9110); the server sends them lower-cased
  grep -qi "^hx-refresh: true" "$workdir/uma-raise.head" || fail "the labour submit does not refresh the log"
  has "$workdir/uma-raise.body" "Raise a labour requisition: done" "the labour submit is not done"
  after="$(raised_count)"
  [ "$((after - before))" = 1 ] || fail "requisitions raised: $before before, $after after (expected one more)"
  fetch "$workdir/jar-uma" uma-log-after GET /web/p/P123/requisitions
  has "$workdir/uma-log-after.body" "$subject" "the log does not list the new requisition"
  as ada tl req ls --project P123 --limit 100 | grep -- "$subject" > "$workdir/cli-new.txt" || fail "tl req ls lacks the new requisition"
  grep -q "uma" "$workdir/cli-new.txt" || fail "tl req ls does not show uma as requester: $(cat "$workdir/cli-new.txt")"
  lacks "$workdir/cli-new.txt" "rob" "tl req ls shows rob, not uma, as requester"
  before="$(event_count)"
  fetch "$workdir/jar-uma" uma-bad POST /web/p/P123/new/RaiseRequisition -H "Origin: $TL_DEMO_URL" \
    -H "X-CSRF-Token: $csrf" -d variant=labor --data-urlencode "subject=$subject" -d craft=Pipefitter \
    -d headcount=0 -d start_date=2026-12-01 -d end_date=2026-12-04 -d priority=normal -d for_record_id=
  has "$workdir/uma-bad.body" "! " "a headcount of 0 answers no status line"
  after="$(event_count)"
  [ "$before" = "$after" ] || fail "a refused headcount wrote events: $before before, $after after"
  echo "PASS clause 4"

  stop_server
  drop_pg
  echo "[$backend] clauses 1-4 passed"
}

for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}; do
  run_backend "$backend"
done

echo
echo "P2-VP1 demo OK on: ${TL_DEMO_BACKENDS:-sqlite postgres}"
