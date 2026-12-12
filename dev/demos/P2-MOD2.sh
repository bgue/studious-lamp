#!/usr/bin/env bash
# Demo for P2-MOD2 (the places of a record and the viewer open, clauses 1 to 10 of
# docs/tickets/P2-MOD2/README.md "Demo"): `just demo P2-MOD2`.
#
# Clauses, each ending in a `PASS clause N: ...` line that is printed only after its check passed:
#   1  xref writes (driver dev/demos/p2_mod2_demo.py xref) on a server with TL_LOCATOR=xref;
#   2  locations with TL_LOCATOR=fake for the five readers (driver fake), its own server run;
#   3  locations with TL_LOCATOR=xref over the T11a values (driver places);
#   4  Open, over HTTP with curl: the stored model's open answers a packet that validates
#      (dev/demos/p2_mod2_packet.py); the external model's locator is handed over unchanged; a
#      hidden, missing, unknown and malformed fragment give ONE refusal (404, same body and headers);
#   5  Bytes, over curl: the signed URL serves GET, HEAD and one byte range with the CORS headers of
#      ADR-0033 decision 4; a bad and a truncated token give one 404 body; a token of a disabled
#      account gives the same 404; no cookie is read or set. Expired and reclassified tokens are
#      proved by tests S3 and S4 and are not slept or scripted here;
#   6  off-test (c): personal off, then a company lock fixed off: viewer/open is the refusal, byte-equal
#      to the hidden case; then both are restored;
#   7  panel and off-test (d): the record's Locations tab shows the hit rows and the View in model
#      button (data-open-fragment) with the pane on; with the pane off the rows stay and the button is
#      absent; the no-place line; the external model's notice on the Models list (no record is linked
#      to the external model, so the tab cannot show it);
#   8  TUI (driver dev/demos/p2_mod2_tui.py tui);
#   9  restricted model: driver dev/demos/p2_mod2_tui.py restricted (API and TUI show it to ipetrov;
#      MCP reads at the lowest clearance for every actor, ADR-0016 section 3, so ipetrov and lhartmann
#      both miss it there), plus the web and open checks here:
#      the controller's tab lists the hit and its open answers a packet; the user's tab omits it and
#      its open is the one refusal;
#  10  agent (driver dev/demos/p2_mod2_demo.py agent).
#
# Each driver prints its checks and a last line `RESULT ...`; a miss exits non-zero and fails its
# clause. `CLAUSES="4 5 6 7"` (a space list, default all) runs only those clauses, so this script is
# accepted without the drivers. Backends: `TL_DEMO_BACKENDS` (space list, default "sqlite postgres");
# postgres is a throw-away database on TL_PG_URL (`just dev up`), dropped afterwards; an unreachable
# server is a failure, not a skip. The servers run in their own process groups and are stopped on exit.
# Nothing is left behind. Exits non-zero (and prints DEMO FAILED) when any clause is not met.
#
# Viewer origin: the server is http://127.0.0.1:<port> and the viewer is http://localhost:<port2>.
# The public address for the signed links is https://tl.demo.example, written into a scratch copy of
# schema/settings/platform.yaml (TL_SETTINGS_PLATFORM_FILE); the shipped platform.yaml is never changed.
# curl fetches the signed links with that prefix replaced by $TL_DEMO_URL (plain http cannot be signed).
# People (password from P2_MOD2_PASSWORD, read from a file, never from a command line): mokafor
# (admin), ipetrov (document controller), lhartmann (user), gwhitfield (read-only client).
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
PUBLIC_ADDRESS="https://tl.demo.example"
PACKET_PREFIX="$PUBLIC_ADDRESS/viewer-bytes/"
LOCATOR_URL="https://files.example.com/vendor.ifc"
NOTICE='external, access not enforced by the platform'
LOCKED="That setting is fixed by your company."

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
export P2_MOD2_WORKDIR="$workdir"
export P2_MOD2_PASSWORD=p200-demo-pass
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
fetch() { # fetch JAR NAME METHOD PATH [curl options]: status in $code; body and headers in $workdir/NAME.*
  local jar="$1" name="$2" method="$3" path="$4"
  shift 4
  code="$(curl -s -b "$jar" -o "$workdir/$name.body" -D "$workdir/$name.head" -w '%{http_code}' -X "$method" "$@" "$TL_DEMO_URL$path")"
}
raw() { # raw NAME URL [curl options]: a request with no cookie jar; status in $code, files $workdir/NAME.*
  local name="$1" url="$2"
  shift 2
  code="$(curl -s -o "$workdir/$name.body" -D "$workdir/$name.head" -w '%{http_code}' "$@" "$url")"
}
expect_code() { [ "$1" = "$2" ] || fail "$3: expected HTTP $2, got $1"; }
has() { grep -qF -- "$2" "$1" || fail "$3"; } # has FILE TEXT MESSAGE (fixed text)
lacks() { ! grep -qF -- "$2" "$1" || fail "$3"; }
csrf_of() { sed -n 's/.*csrf-token" content="\([^"]*\)".*/\1/p' "$1" | head -1; }
head_minus_date() { grep -vi '^date:' "$1" | tr -d '\r'; } # the headers of an answer, without the clock
hdr() { grep -i "^$2:" "$workdir/$1.head" | tr -d '\r' | sed 's/^[^:]*: *//' | head -1 || true; }
hdr_is() { [ "$(hdr "$1" "$2")" = "$3" ] || fail "$4"; } # hdr_is NAME HEADER VALUE MESSAGE
count_of() { grep -o -- "$1" "$2" | wc -l | tr -d ' ' || true; } # count_of PATTERN FILE
rows_of() { tr -d '\n' <"$1" | sed 's#</tr>#&\n#g'; } # one table row per line
sign_in() { # sign_in JAR NAME: a web sign-in; the cookie goes into JAR
  code="$(curl -s -H "Origin: $TL_DEMO_URL" -c "$1" -o "$workdir/$2.body" -D "$workdir/$2.head" -w '%{http_code}' \
    --data-urlencode "username=$2" --data-urlencode "password@$workdir/$2.pw" \
    "$TL_DEMO_URL/web/sign-in")"
}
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
packet_ok() { # packet_ok FILE: the open packet checks (dev/demos/p2_mod2_packet.py)
  uv run python dev/demos/p2_mod2_packet.py "$1" | sed 's/^/  /' || fail "the open packet $1 is not right"
}
source_of() { # source_of FILE MODE: the first source URL of that mode (signed or external), or nothing
  python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); print(next((s["url"] for s in d["sources"] if s["mode"]==sys.argv[2]), ""))' "$1" "$2"
}
record_id_of() { # record_id_of KEY: the record id of a punch item (its key)
  as mokafor tl record show "$1" --project "$PROJECT" | awk '/^id:/{print $2}' | head -n 1
}
punch_key_of() { # punch_key_of SUBJECT: the key of the punch item with that subject
  as mokafor tl punch ls --project "$PROJECT" --limit 500 | grep -F -- "$1" | awk '{print $1}' | head -n 1
}
open_as() { # open_as NAME FRAGMENT FILE: viewer/open of P200 for NAME; status in $code, answer in $workdir/FILE.*
  local name="$1" fragment="$2" file="$3"
  fetch "$workdir/jar-$name" "$file" POST "/web/p/$PROJECT/viewer/open" -H "Origin: $TL_DEMO_URL" \
    -H "X-CSRF-Token: $(cat "$workdir/csrf-$name")" --data-urlencode "fragment=$fragment"
}
prefs_set() { # prefs_set NAME FIELD VALUE: a personal switch (viewer_pane or viewer_navigation) of NAME, through the preferences form
  local name="$1" field="$2" value="$3" csrf
  fetch "$workdir/jar-$name" "prefs-$name" GET /web/me/preferences
  expect_code "$code" 200 "$name's preferences page"
  csrf="$(csrf_of "$workdir/prefs-$name.body")"
  [ -n "$csrf" ] || fail "$name's preferences page carries no CSRF token"
  fetch "$workdir/jar-$name" "prefs-$name-set" POST /web/me/preferences -H "Origin: $TL_DEMO_URL" \
    -H "X-CSRF-Token: $csrf" -d "$field=$value"
  expect_code "$code" 303 "$name's $field=$value"
}

# the scratch platform settings: only api.public_base_url differs (the awk block of P2-VP2.sh)
awk -v want="$PUBLIC_ADDRESS" '
  /key: api.public_base_url/ { found = 1 }
  found && /default:/ { sub(/default: ""/, "default: \"" want "\""); found = 0 }
  { print }' schema/settings/platform.yaml > "$workdir/platform.yaml"
grep -qF "default: \"$PUBLIC_ADDRESS\"" "$workdir/platform.yaml" || fail "the scratch platform settings did not take the address"
export TL_SETTINGS_PLATFORM_FILE="$workdir/platform.yaml"

# the web setup of clauses 4 to 7 and 9: the sign-ins, the CSRF token of each, the stored model's fragment
curl_setup() {
  local who
  step "[$backend] the people sign in on the web; the Models list of each (the CSRF token of each)"
  for who in lhartmann ipetrov gwhitfield; do
    sign_in "$workdir/jar-$who" "$who"
    expect_code "$code" 303 "the $who sign-in"
    fetch "$workdir/jar-$who" "models-$who" GET "/web/p/$PROJECT/models"
    expect_code "$code" 200 "the Models list for $who"
    csrf_of "$workdir/models-$who.body" > "$workdir/csrf-$who"
    [ -s "$workdir/csrf-$who" ] || fail "no CSRF token for $who"
  done
  # the packet carries capabilities ["navigate"] only for a person whose navigation switch is on (a new
  # person has it off); the two people who open models turn their own switch on
  for who in lhartmann ipetrov; do
    prefs_set "$who" viewer_navigation on
  done
  # the stored model's fragment is the data-fragment of the tab's button (so clause 7 supplies clause 4)
  fetch "$workdir/jar-lhartmann" tab-public GET "/web/p/$PROJECT/records/$RID_PUBLIC?tab=locations"
  expect_code "$code" 200 "the Locations tab of the public punch item"
  STORED_FRAG="$(sed -n 's/.*data-fragment="\([^"]*\)".*/\1/p' "$workdir/tab-public.body" | head -n 1)"
  [ -n "$STORED_FRAG" ] || fail "the Locations tab has no View in model button"
}
ensure_stored_packet() { # the open of the stored model for lhartmann, once per run
  [ -s "$workdir/open-stored.body" ] && return 0
  open_as lhartmann "$STORED_FRAG" open-stored
  expect_code "$code" 200 "the open of the stored model"
}

curl_clauses() { # clauses 4 to 7, over the setup of curl_setup
  if want 4; then
    step "[$backend] clause 4: Open: the stored and the external model, and the one refusal"
    ensure_stored_packet
    packet_ok "$workdir/open-stored.body"
    [ -n "$(source_of "$workdir/open-stored.body" signed)" ] || fail "the stored model's packet has no signed source"
    open_as lhartmann "tlf:1/m/$EXTERNAL@~" open-external
    expect_code "$code" 200 "the open of the external model"
    packet_ok "$workdir/open-external.body"
    [ "$(source_of "$workdir/open-external.body" external)" = "$LOCATOR_URL" ] \
      || fail "the external model's locator was not handed over unchanged"
    open_as lhartmann "tlf:1/m/$HIDDEN@~" refuse-hidden
    expect_code "$code" 404 "the open of the hidden model"
    open_as lhartmann "tlf:1/m/$MISSING@~" refuse-missing
    expect_code "$code" 404 "the open of a missing model"
    open_as lhartmann "tlf:1/m/$RID_NONE@~" refuse-unknown
    expect_code "$code" 404 "the open of an unknown record"
    open_as lhartmann "x" refuse-malformed
    expect_code "$code" 404 "the open of a malformed fragment"
    for name in refuse-missing refuse-unknown refuse-malformed; do
      cmp -s "$workdir/refuse-hidden.body" "$workdir/$name.body" || fail "$name is not the body of the hidden refusal"
      [ "$(head_minus_date "$workdir/refuse-hidden.head")" = "$(head_minus_date "$workdir/$name.head")" ] \
        || fail "$name has other headers than the hidden refusal"
    done
    echo "  refusal (404, the same body and headers for all four): $(cat "$workdir/refuse-hidden.body")"
    clause 4 "the stored model's open answers a packet that validates (signed sources under $PACKET_PREFIX, ttl_seconds and navigate only); the external model's locator is handed over unchanged; a hidden, missing, unknown and malformed fragment give one 404 refusal, the same body and headers"
  fi

  if want 5; then
    step "[$backend] clause 5: Bytes: GET, HEAD, one range, CORS; the bad and truncated tokens; a disabled account"
    ensure_stored_packet
    local signed_url bytes_path bytes_url size
    signed_url="$(source_of "$workdir/open-stored.body" signed)"
    bytes_path="${signed_url#"$PACKET_PREFIX"}"
    [ -n "$signed_url" ] && [ "$bytes_path" != "$signed_url" ] || fail "the signed source has not the public address"
    bytes_url="$TL_DEMO_URL/viewer-bytes/$bytes_path"
    raw bytes-get "$bytes_url" -H "Origin: $viewer_addr"
    expect_code "$code" 200 "the GET of the signed bytes"
    size="$(wc -c < "$workdir/bytes-get.body" | tr -d ' ')"
    [ "$size" -gt 0 ] || fail "the signed bytes are empty"
    hdr_is bytes-get access-control-allow-origin "$viewer_addr" "the GET has not the viewer origin"
    hdr_is bytes-get access-control-expose-headers "Accept-Ranges, Content-Length, Content-Range" "the GET exposes other headers"
    case "$(hdr bytes-get vary)" in *Origin*) ;; *) fail "the GET has no Vary: Origin" ;; esac
    lacks "$workdir/bytes-get.head" 'access-control-allow-credentials' "the GET allows credentials"
    hdr_is bytes-get cache-control "private, no-store" "the GET is cacheable"
    hdr_is bytes-get content-type "application/octet-stream" "the GET is not octet-stream"
    hdr_is bytes-get x-content-type-options "nosniff" "the GET has no nosniff"
    hdr_is bytes-get accept-ranges "bytes" "the GET does not accept ranges"
    lacks "$workdir/bytes-get.head" 'set-cookie' "the bytes route sets a cookie"
    raw bytes-head "$bytes_url" -I -H "Origin: $viewer_addr"
    expect_code "$code" 200 "the HEAD of the signed bytes"
    hdr_is bytes-head content-length "$size" "the HEAD gives another length"
    raw bytes-range "$bytes_url" -H "Origin: $viewer_addr" -H "Range: bytes=0-9"
    expect_code "$code" 206 "one byte range"
    case "$(hdr bytes-range content-range)" in "bytes 0-9/"*) ;; *) fail "the range has no Content-Range for bytes 0-9" ;; esac
    [ "$(wc -c < "$workdir/bytes-range.body" | tr -d ' ')" = 10 ] || fail "the range is not 10 bytes"
    raw bytes-cookie "$bytes_url" -b "$workdir/jar-lhartmann" -H "Origin: $viewer_addr"
    expect_code "$code" 200 "the GET with a cookie jar"
    lacks "$workdir/bytes-cookie.head" 'set-cookie' "the bytes route set a cookie"
    raw bytes-bad "$TL_DEMO_URL/viewer-bytes/not-a-token" -H "Origin: $viewer_addr"
    expect_code "$code" 404 "a bad token"
    raw bytes-trunc "$TL_DEMO_URL/viewer-bytes/${bytes_path%?}" -H "Origin: $viewer_addr"
    expect_code "$code" 404 "a truncated token"
    cmp -s "$workdir/bytes-bad.body" "$workdir/bytes-trunc.body" || fail "the bad and the truncated token differ in body"
    [ "$(head_minus_date "$workdir/bytes-bad.head")" = "$(head_minus_date "$workdir/bytes-trunc.head")" ] \
      || fail "the bad and the truncated token differ in headers"
    # a disabled account: its token works until the account is disabled, then it is the same 404
    password_file kenji "$P2_MOD2_PASSWORD"
    printf '%s' "$P2_MOD2_PASSWORD" | as mokafor tl admin user add kenji --display-name "Kenji" --password-stdin >/dev/null \
      || fail "the account kenji"
    as mokafor tl admin roles grant kenji --project "$PROJECT" --module models --role user --reason demo >/dev/null \
      || fail "grant models to kenji"
    sign_in "$workdir/jar-kenji" kenji
    expect_code "$code" 303 "the kenji sign-in"
    fetch "$workdir/jar-kenji" models-kenji GET "/web/p/$PROJECT/models"
    csrf_of "$workdir/models-kenji.body" > "$workdir/csrf-kenji"
    open_as kenji "$STORED_FRAG" open-kenji
    expect_code "$code" 200 "kenji's open of the stored model"
    local kenji_signed kenji_path
    kenji_signed="$(source_of "$workdir/open-kenji.body" signed)"
    kenji_path="${kenji_signed#"$PACKET_PREFIX"}"
    [ -n "$kenji_path" ] && [ "$kenji_path" != "$kenji_signed" ] || fail "kenji's packet has no signed source"
    raw bytes-kenji-before "$TL_DEMO_URL/viewer-bytes/$kenji_path" -H "Origin: $viewer_addr"
    expect_code "$code" 200 "kenji's bytes before the account is disabled"
    as mokafor tl admin user disable kenji --reason demo >/dev/null || fail "disable kenji"
    raw bytes-kenji "$TL_DEMO_URL/viewer-bytes/$kenji_path" -H "Origin: $viewer_addr"
    expect_code "$code" 404 "the token of a disabled account"
    cmp -s "$workdir/bytes-bad.body" "$workdir/bytes-kenji.body" || fail "the disabled account's 404 is not the bad token's body"
    clause 5 "the signed URL serves GET (200), HEAD and one range (206, Content-Range) with the CORS headers for $viewer_addr (Vary: Origin, no credentials); the bad and the truncated token answer one 404 body; a token of the disabled account kenji answers the same 404; no cookie is read or set (no Set-Cookie). Expired and reclassified tokens are proved by tests S3 and S4, not slept or scripted here"
  fi

  if want 6; then
    step "[$backend] clause 6: off-test (c): personal off, then a company lock fixed off"
    prefs_set lhartmann viewer_pane off
    open_as lhartmann "tlf:1/m/$HIDDEN@~" off-hidden
    expect_code "$code" 404 "the open of the hidden model"
    open_as lhartmann "$STORED_FRAG" off-personal
    expect_code "$code" 404 "the open with the pane off for the person"
    cmp -s "$workdir/off-hidden.body" "$workdir/off-personal.body" || fail "the pane-off refusal is not the hidden refusal's body"
    as mokafor tl config set ui.web.viewer_pane false --company --reason "demo: the company fixes the pane off" >/dev/null \
      || fail "set the company value off"
    as mokafor tl config lock ui.web.viewer_pane --reason "demo: the company fixes the pane off" >/dev/null || fail "lock the pane switch"
    fetch "$workdir/jar-lhartmann" prefs-locked POST /web/me/preferences -H "Origin: $TL_DEMO_URL" \
      -H "X-CSRF-Token: $(csrf_of "$workdir/prefs-lhartmann.body")" -d viewer_pane=on
    expect_code "$code" 403 "the write under the company lock"
    has "$workdir/prefs-locked.body" "$LOCKED" "the locked refusal has not the fixed text"
    open_as lhartmann "$STORED_FRAG" off-locked
    expect_code "$code" 404 "the open under the company lock"
    cmp -s "$workdir/off-hidden.body" "$workdir/off-locked.body" || fail "the locked refusal is not the hidden refusal's body"
    as mokafor tl config lock ui.web.viewer_pane --unlock --reason "demo: the lock is over" >/dev/null || fail "unlock the pane switch"
    as mokafor tl config set ui.web.viewer_pane true --company --reason "demo: the company value is back on" >/dev/null \
      || fail "restore the company value"
    prefs_set lhartmann viewer_pane on
    open_as lhartmann "$STORED_FRAG" open-restored
    expect_code "$code" 200 "the open after the restore"
    clause 6 "personal off: the open of the stored model is the refusal, byte-equal to the hidden case; with the company lock fixed off the switch is refused (403, fixed text) and the open is the same refusal; the lock and the personal switch are restored and the open answers again"
  fi

  if want 7; then
    step "[$backend] clause 7: panel and off-test (d): the Locations tab with the pane on and off; the notice"
    fetch "$workdir/jar-lhartmann" tab-on GET "/web/p/$PROJECT/records/$RID_PUBLIC?tab=locations"
    expect_code "$code" 200 "the Locations tab with the pane on"
    has "$workdir/tab-on.body" 'data-open-fragment' "the pane on: no View in model button"
    has "$workdir/tab-on.body" 'View in model' "the pane on: no View in model text"
    rows_on="$(count_of '<tr><td>Model' "$workdir/tab-on.body")"
    [ "$rows_on" -ge 1 ] || fail "the Locations tab shows no hit row"
    prefs_set lhartmann viewer_pane off
    fetch "$workdir/jar-lhartmann" tab-off GET "/web/p/$PROJECT/records/$RID_PUBLIC?tab=locations"
    expect_code "$code" 200 "the Locations tab with the pane off"
    lacks "$workdir/tab-off.body" 'data-open-fragment' "the pane off: the View in model button is shown"
    [ "$(count_of '<tr><td>Model' "$workdir/tab-off.body")" = "$rows_on" ] || fail "the pane off changed the hit rows"
    prefs_set lhartmann viewer_pane on
    fetch "$workdir/jar-lhartmann" tab-none GET "/web/p/$PROJECT/records/$RID_NONE?tab=locations"
    expect_code "$code" 200 "the Locations tab of the record with no place"
    has "$workdir/tab-none.body" 'This record is not placed in any model or drawing.' "the no-place line is not shown"
    fetch "$workdir/jar-lhartmann" models-notice GET "/web/p/$PROJECT/models"
    rows_of "$workdir/models-notice.body" | grep -F "Vendor model" | grep -qF "$NOTICE" \
      || fail "the external model's row has no notice"
    rows_of "$workdir/models-notice.body" | grep -F "Tank farm unit model" | grep -qF "$NOTICE" \
      && fail "the stored model's row carries the external notice"
    clause 7 "the Locations tab of the public punch item shows $rows_on hit row(s) and the View in model button (data-open-fragment); with the pane off the same $rows_on row(s) stay and the button is absent; the record with no place shows its line; the external model's row on the Models list carries \"$NOTICE\""
  fi
}

run_backend() {
  local backend="$1" port viewer_addr who gen_out t0
  local STORED EXTERNAL HIDDEN MISSING RID_PUBLIC RID_HIDDEN RID_NONE STORED_FRAG RESULT rows_on
  t0=$SECONDS
  step "[$backend] a new ledger: the P200 demo project (sections core, engineering, documents, models)"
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
  gen_out="$(quiet uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT" --sections core,engineering,documents,models)" \
    || fail "the generator"
  echo "$gen_out" | grep -E '^(core|engineering|documents|models|total) ' | sed 's/^/  /'
  echo "  generator: $((SECONDS - g0)) s"

  step "[$backend] people: four seeded accounts sign in; the agent account triage; the models role of P200"
  for who in mokafor ipetrov lhartmann gwhitfield; do
    password_file "$who" "$P2_MOD2_PASSWORD"
    printf '%s' "$P2_MOD2_PASSWORD" | as "$who" tl login "$who" --password-stdin >/dev/null || fail "sign in $who"
  done
  as mokafor tl admin user add triage --kind agent >/dev/null || fail "the agent account triage"
  for who in ipetrov lhartmann triage; do
    as mokafor tl admin roles grant "$who" --project "$PROJECT" --module models --role user --reason demo >/dev/null \
      || fail "grant the models role to $who"
  done
  local out
  out="$(as ipetrov tl model register "Vendor model" --locator "$LOCATOR_URL" --project "$PROJECT")" \
    || fail "register the external model as ipetrov"
  EXTERNAL="$(awk '/^registered /{print $2}' <<<"$out")"
  [ -n "$EXTERNAL" ] || fail "the external model has no id"
  STORED="$(as mokafor tl model list --project "$PROJECT" | awk '/MDL-0001/{print $1}' | head -n 1)"
  HIDDEN="$(as mokafor tl model list --project "$PROJECT" | awk '/MDL-0002/{print $1}' | head -n 1)"
  [ -n "$STORED" ] && [ -n "$HIDDEN" ] || fail "the stored models are not in the list"
  MISSING="01$(printf 'A%.0s' {1..24})"
  RID_PUBLIC="$(record_id_of "$(punch_key_of "MDL demo: valve on the unit model")")"
  RID_HIDDEN="$(record_id_of "$(punch_key_of "MDL demo: line on the crude transfer model")")"
  RID_NONE="$(record_id_of "$(punch_key_of "MDL demo: no place recorded")")"
  [ -n "$RID_PUBLIC" ] && [ -n "$RID_HIDDEN" ] && [ -n "$RID_NONE" ] || fail "a punch item of the models section is missing"

  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  export TL_API_URL="$TL_DEMO_URL"
  viewer_addr="http://localhost:$(free_port)"

  if want 2; then
    step "[$backend] clause 2: locations with TL_LOCATOR=fake, the five readers (driver fake)"
    export TL_LOCATOR=fake
    start_server fake
    driver 2 p2_mod2_demo.py fake
    stop_server
    clause 2 "$RESULT"
  fi

  if [ -n "$(for n in 1 3 4 5 6 7 8 9 10; do want "$n" && echo "$n"; done)" ]; then
    step "[$backend] the pane: viewer origin, company allowance, project flag (set before the second start)"
    as mokafor tl config set viewer.origin "$viewer_addr" --company --reason demo --accept-risk >/dev/null || fail "set the viewer origin"
    as mokafor tl config set viewer.pane.allowed true --company --reason demo >/dev/null || fail "allow the pane for the company"
    as mokafor tl config set viewer.pane.enabled true --project "$PROJECT" --reason demo >/dev/null || fail "enable the pane for P200"
    export TL_LOCATOR=xref TL_WEB=on
    start_server xref

    if want 1; then
      step "[$backend] clause 1: xref writes (driver xref)"
      driver 1 p2_mod2_demo.py xref
      clause 1 "$RESULT"
    fi
    if want 3; then
      step "[$backend] clause 3: locations with TL_LOCATOR=xref over the T11a values (driver places)"
      driver 3 p2_mod2_demo.py places
      clause 3 "$RESULT"
    fi
    if want 4 || want 5 || want 6 || want 7 || want 9; then
      curl_setup
    fi
    if want 4 || want 5 || want 6 || want 7; then
      curl_clauses
    fi
    if want 8; then
      step "[$backend] clause 8: the TUI (driver tui)"
      driver 8 p2_mod2_tui.py tui
      clause 8 "$RESULT"
    fi
    if want 9; then
      step "[$backend] clause 9: the restricted model (driver restricted, and the web and open checks)"
      driver 9 p2_mod2_tui.py restricted
      fetch "$workdir/jar-ipetrov" tab-hidden-ip GET "/web/p/$PROJECT/records/$RID_HIDDEN?tab=locations"
      expect_code "$code" 200 "the controller's Locations tab"
      local hidden_frag
      hidden_frag="$(sed -n 's/.*data-fragment="\([^"]*\)".*/\1/p' "$workdir/tab-hidden-ip.body" | head -n 1)"
      [ -n "$hidden_frag" ] || fail "the controller's tab does not list the restricted model's hit"
      open_as ipetrov "$hidden_frag" open-hidden-ip
      expect_code "$code" 200 "the controller's open of the restricted model"
      packet_ok "$workdir/open-hidden-ip.body"
      fetch "$workdir/jar-lhartmann" tab-hidden-lh GET "/web/p/$PROJECT/records/$RID_HIDDEN?tab=locations"
      expect_code "$code" 200 "the user's Locations tab"
      lacks "$workdir/tab-hidden-lh.body" 'data-fragment' "the user's tab lists the restricted model's hit"
      has "$workdir/tab-hidden-lh.body" 'This record is not placed in any model or drawing.' "the user's tab has not the no-place line"
      open_as lhartmann "tlf:1/m/$HIDDEN@~" refuse-restricted
      expect_code "$code" 404 "the user's open of the restricted model"
      open_as lhartmann "tlf:1/m/$MISSING@~" refuse-restricted-missing
      expect_code "$code" 404 "the user's open of a missing model"
      cmp -s "$workdir/refuse-restricted-missing.body" "$workdir/refuse-restricted.body" \
        || fail "the user's refusal is not the one refusal of a missing model"
      clause 9 "$RESULT; the controller's tab lists the restricted model's hit and its open answers a packet; the user's tab omits the hit and the open is the one refusal"
    fi
    if want 10; then
      step "[$backend] clause 10: the agent (driver agent)"
      driver 10 p2_mod2_demo.py agent
      clause 10 "$RESULT"
    fi
    stop_server
  fi

  echo "[$backend] clauses of $CLAUSES run in $((SECONDS - t0)) s"
  drop_pg
}

for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}; do
  run_backend "$backend"
done

echo
echo "P2-MOD2 demo: all clauses passed on ${TL_DEMO_BACKENDS:-sqlite postgres} (${CLAUSES}; $((SECONDS - t_start)) s)"
