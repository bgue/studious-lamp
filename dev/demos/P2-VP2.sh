#!/usr/bin/env bash
# Demo for P2-VP2 (the viewer pane of the web client, clauses 1 to 8 of docs/tickets/P2-VP2/README.md
# "Demo"): `just demo P2-VP2`.
#
# Clauses, each ending in a `PASS clause N: ...` line that is printed only after its check returned
# success, over HTTP with curl and a cookie jar against a real server on a free loopback port:
#   1  the viewer kit: the six artefacts; every fragment vector agrees with the parser; every sample
#      packet and message validates against bridge-messages.schema.json; no kit or viewer source names
#      xeokit or web-ifc code (the checks are dev/demos/p2_vp2_demo.py kit; counts are printed);
#   2  off by default: with no viewer origin a record page has no rail, no slot and no bridge script,
#      and GET /web/p/P123/pane is empty; a same-site origin is refused at the settings write;
#   3  on, collapsed, on demand: origin, company allowance and project flag set; the record page shows
#      the rail and an empty slot, no frame; /pane returns the frame with the exact sandbox and an
#      empty allow; the CSP frame-src is the origin and byte-equal with the pane on and off;
#   4  the bridge: `just test-js` (node 22) passes; its pass and fail counts, and the hostile-case and
#      accepted-flow lines with their counts, are printed;
#   5  personal off: amy's pages lose the rail, /pane is empty and equal to the flag-off answer, uma is
#      unchanged; a company lock fixes the switch; an agent token cannot set it; a new person has
#      data-navigation="off", and turning the second switch on changes only that attribute.
#   6  Models: `tl model` registers a stored and an external model and a scope; the list page shows
#      both (the external one with its notice); an unknown project is the page of one with no models.
#      Restricted-model and class checks are not scripted until MOD-2 (tests T10, T11, S5 prove them).
#   7  photos through the web route (cookie and CSRF): a GIF, an SVG, a disguised file and 16 MiB are
#      refused; the same JPEG again is the same upload id; two photos are attached to a punch item
#      raised on the form and show on its record; an eleventh photo is refused; the held bound (429
#      held_full) and the rate (429 rate_limited) answer with Retry-After; a malformed project is the
#      404 page. The RFI photo form is not in (T14b is not built). The settings are lowered for the
#      429 checks and restored after them.
#   8  late delivery: a create with a photo captured 48 hours before delivery is accepted, and the
#      same Idempotency-Key again writes once; captured 240 hours before is refused whole (409
#      too_late, nothing written, the upload freed); a create with a claimed photo is 422 upload_missing.
#
# Viewer origin: the server is http://127.0.0.1:<port> and the viewer is http://localhost:<port2>, a
# different host and port (in dev and test an IP or localhost is an allowed viewer origin,
# tl_core/viewer/origin.py). The same-site refusal (clause 2) uses a scratch copy of the platform
# settings with api.public_base_url set to https://tl.acme.example and the origin
# https://viewer.acme.example, a sibling of it. The shipped schema/settings/platform.yaml is never
# changed: only the scratch copy is read, through TL_SETTINGS_PLATFORM_FILE, and only that call exports it.
#
# Settings: the company keys (viewer.origin is dangerous, so --accept-risk) are written by ada, an
# admin; the project flag by ada for P123. viewer.origin takes effect at restart (the page policy is
# built from it), so the server runs once without the origin (clause 2) and once with it (clauses 3
# to 5). ui.web.viewer_pane and ui.web.viewer_navigation are written only by the people themselves,
# through POST /web/me/preferences, except the company lock of clause 5.
#
# Backends: `TL_DEMO_BACKENDS` is a space-separated list, default "sqlite postgres". Postgres is a
# throw-away database on TL_PG_URL (default postgresql://postgres:postgres@localhost:5432/tl_test,
# `just dev up`), dropped afterwards; an unreachable server is a failure, not a skip. The server runs in
# its own process group and is stopped on exit. Nothing is left behind. Exits non-zero (and prints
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
export TL_ENV="${TL_ENV:-dev}"
export TL_PG_URL="${TL_PG_URL:-postgresql://postgres:postgres@localhost:5432/tl_test}"
export TL_OBJECT_ROOT="$workdir/objects"
export TL_WEB=on
unset TL_SCHEMA_DIR TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN
unset TL_SETTINGS_PLATFORM_FILE

STANDARDS=schema/fixtures/standards/co.acme.standards@1.0.0.yaml
AWP_STANDARDS=schema/fixtures/standards/co.acme.awp@1.0.0.yaml
IWP=P123-IWP-PIP-0001
SAME_SITE_PRODUCT="https://tl.acme.example"
SAME_SITE_VIEWER="https://viewer.acme.example"
# the viewer's own text (the frame, the rail) and the sandbox the constraints sheet fixes
SANDBOX='sandbox="allow-scripts allow-same-origin allow-downloads"'
LOCKED="That setting is fixed by your company."

# `uv` prints a harmless UV_NATIVE_TLS deprecation warning on every call in the build container.
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
tl() { quiet uv run tl "$@"; }
step() { printf '\n== %s\n' "$*"; }
fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
clause() { echo "PASS clause $1: $2"; }
as() { # as NAME cmd...: run a command with that person's CLI session
  local who="$1"; shift
  TL_SESSION_FILE="$workdir/session-$who.json" "$@"
}
refuse() { # refuse TEXT cmd...: the command must fail and say TEXT
  local text="$1" out; shift
  if out="$("$@" 2>&1)"; then echo "$out"; fail "this was accepted: $*"; fi
  echo "$out" | grep -v 'UV_NATIVE_TLS' | sed 's/^/  /'
  case "$out" in *"$text"*) ;; *) fail "expected the refusal: $text" ;; esac
}
password_file() { printf '%s' "$2" > "$workdir/$1.pw"; } # the password goes to a file, never to a command line
fetch() { # fetch JAR NAME METHOD PATH [curl options]: status in $code; body and headers in $workdir/NAME.*
  local jar="$1" name="$2" method="$3" path="$4"
  shift 4
  code="$(curl -s -b "$jar" -o "$workdir/$name.body" -D "$workdir/$name.head" -w '%{http_code}' -X "$method" "$@" "$TL_DEMO_URL$path")"
}
expect_code() { [ "$1" = "$2" ] || fail "$3: expected HTTP $2, got $1"; }
has() { grep -qF -- "$2" "$1" || fail "$3"; } # has FILE TEXT MESSAGE (fixed text)
lacks() { ! grep -qF -- "$2" "$1" || fail "$3"; }
csrf_of() { sed -n 's/.*csrf-token" content="\([^"]*\)".*/\1/p' "$1" | head -1; }
csp_of() { grep -i '^content-security-policy:' "$1" | tr -d '\r'; }
head_minus_date() { grep -vi '^date:' "$1" | tr -d '\r'; } # the headers of an answer, without the clock
sign_in() { # sign_in JAR NAME: a web sign-in; the cookie goes into JAR
  code="$(curl -s -H "Origin: $TL_DEMO_URL" -c "$1" -o "$workdir/$2.body" -D "$workdir/$2.head" -w '%{http_code}' \
    --data-urlencode "username=$2" --data-urlencode "password@$workdir/$2.pw" \
    "$TL_DEMO_URL/web/sign-in")"
}
pane_requests() { # the /pane requests the server logged so far (uvicorn logs each request)
  sleep 0.2
  grep -c "GET /web/p/$PROJECT/pane " "$workdir/server-$backend-origin.log" || true
}
pane_setting() { as ada tl config set viewer.pane.enabled "$1" --project "$PROJECT" --reason demo >/dev/null || fail "set the project flag to $1"; }
free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
# clauses 6 to 8: the web upload route and the punch create form, as uma (cookie jar, CSRF token)
upload() { # upload NAME FILE: one file to the upload route; code in $code, answer in $workdir/NAME.*
  local name="$1" file="$2"
  code="$(curl -s -b "$workdir/jar-uma" -H "Origin: $TL_DEMO_URL" -H "X-CSRF-Token: $uma_csrf" \
    -o "$workdir/$name.body" -D "$workdir/$name.head" -w '%{http_code}' -F "file=@$file" \
    "$TL_DEMO_URL/web/uploads/p/$PROJECT")"
}
upload_id() { sed -n 's/.*"upload_id": *"\([^"]*\)".*/\1/p' "$workdir/$1.body" | head -1; }
punch() { # punch NAME KEY CAPTURED UPLOAD_ID...: uma's punch form with that Idempotency-Key; code in $code
  local name="$1" key="$2" captured="$3" id
  shift 3
  local args=(--data-urlencode "subject=Touch up paint, grid C4" --data-urlencode "category=B")
  [ -z "$captured" ] || args+=(--data-urlencode "captured_at=$captured")
  for id in "$@"; do args+=(--data-urlencode "upload_ids=$id"); done
  code="$(curl -s -b "$workdir/jar-uma" -H "Origin: $TL_DEMO_URL" -H "X-CSRF-Token: $uma_csrf" \
    -H "Idempotency-Key: $key" -o "$workdir/$name.body" -D "$workdir/$name.head" -w '%{http_code}' \
    "${args[@]}" "$TL_DEMO_URL/web/p/$PROJECT/new/RaisePunchItem")"
}
refusal_of() { # refusal_of NAME: the X-Refusal-Reason header of an answer, or nothing
  grep -i '^x-refusal-reason:' "$workdir/$1.head" | tr -d '\r\n' | sed 's/^[^:]*: *//' || true
}
retry_after_of() { grep -ic '^retry-after: *[0-9]' "$workdir/$1.head" || true; }
items() { as uma tl punch ls --project "$PROJECT" --limit 500 | awk '/^P123-PUN-/{print $1}' | sort | wc -l | tr -d ' '; }
last_item() { as uma tl punch ls --project "$PROJECT" --limit 500 | awk '/^P123-PUN-/{print $1}' | sort | tail -1; }
count_of() { grep -o -- "$1" "$2" | wc -l | tr -d ' ' || true; } # count_of PATTERN FILE
rows_of() { tr -d '\n' <"$1" | sed 's#</tr>#&\n#g'; } # one table row per line

start_server() { # start_server LABEL: the API of `tl serve` on TL_DEMO_URL, in its own process group, waiting on /health
  setsid uv run tl serve --port "${TL_DEMO_URL##*:}" >"$workdir/server-$backend-$1.log" 2>&1 &
  server_pid=$!
  for _ in $(seq 1 150); do
    curl -fs "$TL_DEMO_URL/health" >/dev/null 2>&1 && break
    sleep 0.1
  done
  curl -fs "$TL_DEMO_URL/health" | grep -q '"status":"ok"' || { cat "$workdir/server-$backend-$1.log" >&2; fail "the server did not start ($1)"; }
}

# the scratch platform settings for the same-site refusal: only api.public_base_url differs
awk -v want="$SAME_SITE_PRODUCT" '
  /key: api.public_base_url/ { found = 1 }
  found && /default:/ { sub(/default: ""/, "default: \"" want "\""); found = 0 }
  { print }' schema/settings/platform.yaml > "$workdir/platform.yaml"
grep -qF "default: \"$SAME_SITE_PRODUCT\"" "$workdir/platform.yaml" || fail "the scratch platform settings did not take the address"

run_backend() {
  local backend="$1" port viewer record_path before_csp csp_on csp_off flag_off wren_before wren_after token
  local viewer_addr
  step "[$backend] a new ledger: an admin (ada), two people (uma, amy) and the dev account (demo)"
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
  tl init --dev 2>"$workdir/init.err" >/dev/null || { cat "$workdir/init.err" >&2; fail "tl init --dev"; }
  printf 'demo\n' | as demo tl login demo --password-stdin >/dev/null
  printf '%s\n' "a long passphrase for ada" | as demo tl admin user add ada --display-name "Ada" --role admin --password-stdin >/dev/null
  for who in uma amy; do
    printf '%s\n' "a long passphrase for $who" | as demo tl admin user add "$who" --display-name "$who" --password-stdin >/dev/null
    password_file "$who" "a long passphrase for $who"
  done
  password_file ada "a long passphrase for ada"
  for who in ada uma amy; do
    printf '%s\n' "a long passphrase for $who" | as "$who" tl login "$who" --password-stdin >/dev/null
  done
  as ada tl standards load "$STANDARDS" >/dev/null
  as ada tl standards load "$AWP_STANDARDS" >/dev/null
  out="$(as ada tl awp iwp create --project "$PROJECT" --discipline PIP --title "Pipe rack spools, level 1")"
  echo "$out" | grep -q "$IWP" || fail "the IWP is not $IWP: $out"
  port="$(free_port)"
  export TL_DEMO_URL="http://127.0.0.1:$port"
  viewer_addr="http://localhost:$(free_port)"

  step "[$backend] clause 1: the viewer kit (six artefacts, the fragment vectors, the samples, no viewer library)"
  quiet uv run python dev/demos/p2_vp2_demo.py kit 2>"$workdir/kit.err" | tee "$workdir/kit.out" \
    || { grep -v 'UV_NATIVE_TLS' "$workdir/kit.err" >&2; fail "the viewer kit check"; }
  grep -q "^artefacts: 6 of 6" "$workdir/kit.out" || fail "the artefacts line is not 6 of 6"
  clause 1 "$(sed -n 's/^fragment vectors: \([0-9]*\) accepted agree.* \([0-9]*\) refused agree.*/\1 accepted and \2 refused vectors agree with the parser/p' "$workdir/kit.out"); $(sed -n 's/^samples: //p' "$workdir/kit.out"); no kit or viewer source names xeokit or web-ifc code"

  step "[$backend] clause 2: no viewer origin: no rail, no slot, no bridge script; /pane is empty; a same-site origin is refused"
  start_server unset
  sign_in "$workdir/jar-amy" amy
  expect_code "$code" 303 "the amy sign-in"
  fetch "$workdir/jar-amy" iwp-log GET "/web/p/$PROJECT/iwps"
  expect_code "$code" 200 "the IWP log"
  record_path="$(sed -n 's/.*\(\/web\/p\/P123\/records\/[^"]*\)".*/\1/p' "$workdir/iwp-log.body" | head -1)"
  [ -n "$record_path" ] || fail "the IWP log links to no record page"
  fetch "$workdir/jar-amy" record-off GET "$record_path"
  expect_code "$code" 200 "the record page with no origin"
  lacks "$workdir/record-off.body" 'id="tl-viewer' "a record page with no origin has a viewer element"
  lacks "$workdir/record-off.body" 'tl-viewer-slot' "a record page with no origin has a slot element"
  lacks "$workdir/record-off.body" 'viewerbridge.js' "a record page with no origin has the bridge script"
  has "$workdir/record-off.head" "frame-src 'none'" "the policy with no origin is not frame-src 'none'"
  fetch "$workdir/jar-amy" pane-off GET "/web/p/$PROJECT/pane"
  expect_code "$code" 200 "/pane with no origin"
  [ ! -s "$workdir/pane-off.body" ] || fail "/pane with no origin is not empty"
  ( export TL_SETTINGS_PLATFORM_FILE="$workdir/platform.yaml"
    refuse "must be on a different domain from this product" \
      as ada tl config set viewer.origin "$SAME_SITE_VIEWER" --company --reason demo --accept-risk )
  [ "$(as ada tl config get viewer.origin --json 2>/dev/null | tail -1)" = '""' ] || fail "a refused origin was written"
  stop_server
  clause 2 "no origin: the record page has no rail, slot or bridge script and /pane is empty (200, 0 bytes); a same-site origin ($SAME_SITE_VIEWER under $SAME_SITE_PRODUCT) is refused and nothing is written"

  step "[$backend] clause 3: origin, company allowance and project flag set; the rail only, the frame on demand, the CSP the same on and off"
  as ada tl config set viewer.origin "$viewer_addr" --company --reason demo --accept-risk >/dev/null || fail "set the viewer origin"
  as ada tl config set viewer.pane.allowed true --company --reason demo >/dev/null || fail "allow the pane for the company"
  pane_setting true
  start_server origin
  sign_in "$workdir/jar-amy" amy
  expect_code "$code" 303 "the amy sign-in"
  requests_before="$(pane_requests)"
  fetch "$workdir/jar-amy" record-on GET "$record_path"
  expect_code "$code" 200 "the record page with the pane on"
  [ "$(pane_requests)" = "$requests_before" ] || fail "the record page asked for /pane before the rail was pressed"
  has "$workdir/record-on.body" 'id="tl-viewer-rail"' "the rail is missing with the pane on"
  has "$workdir/record-on.body" 'id="tl-viewer-slot"' "the slot is missing with the pane on"
  has "$workdir/record-on.body" "hx-get=\"/web/p/$PROJECT/pane\"" "the rail does not ask for /pane"
  lacks "$workdir/record-on.body" '<iframe' "a frame is drawn before the rail is opened"
  lacks "$workdir/record-on.body" 'tl-viewer-frame' "a frame is drawn before the rail is opened"
  grep 'id="tl-viewer-rail"' "$workdir/record-on.body" | grep -qF 'hx-trigger' && fail "the rail asks for /pane on load"
  csp_on="$(csp_of "$workdir/record-on.head")"
  has "$workdir/record-on.head" "frame-src $viewer_addr" "the policy's frame-src is not the viewer origin"
  fetch "$workdir/jar-amy" pane-on GET "/web/p/$PROJECT/pane"
  expect_code "$code" 200 "/pane with the pane on"
  [ "$(pane_requests)" = "$((requests_before + 1))" ] || fail "the rail press did not make exactly one /pane request"
  has "$workdir/pane-on.body" "<iframe id=\"tl-viewer-frame\"" "/pane gives no frame"
  has "$workdir/pane-on.body" "$SANDBOX" "the frame has not the exact sandbox"
  has "$workdir/pane-on.body" 'allow=""' "the frame has not the empty allow"
  lacks "$workdir/pane-on.body" 'allowfullscreen' "the frame allows fullscreen"
  has "$workdir/pane-on.body" "src=\"$viewer_addr/\"" "the frame does not load the viewer origin"
  pane_setting false
  fetch "$workdir/jar-amy" record-flag-off GET "$record_path"
  csp_off="$(csp_of "$workdir/record-flag-off.head")"
  [ "$csp_on" = "$csp_off" ] || fail "the policy differs with the pane on and off"
  lacks "$workdir/record-flag-off.body" 'id="tl-viewer-rail"' "the rail is drawn with the project flag off"
  fetch "$workdir/jar-amy" pane-flag-off GET "/web/p/$PROJECT/pane"
  [ ! -s "$workdir/pane-flag-off.body" ] || fail "/pane with the project flag off is not empty"
  pane_setting true
  echo "  the policy with the pane on and off: $csp_on"
  clause 3 "rail only and an empty slot, no frame, and no /pane request until the rail is pressed (one request then); /pane gives the frame with $SANDBOX and allow=\"\"; frame-src $viewer_addr on the pane-on and pane-off pages, byte-equal"

  step "[$backend] clause 4: the bridge, just test-js under node 22"
  just test-js >"$workdir/test-js.out" 2>&1 || { cat "$workdir/test-js.out" >&2; fail "just test-js"; }
  local passed failed hostile_line accepted_line dropped accepted
  passed="$(sed -n 's/^.*pass \([0-9][0-9]*\)$/\1/p' "$workdir/test-js.out" | tail -1)"
  failed="$(sed -n 's/^.*fail \([0-9][0-9]*\)$/\1/p' "$workdir/test-js.out" | tail -1)"
  [ -n "$passed" ] && [ "$passed" -gt 0 ] || fail "just test-js reports no passing tests"
  [ "$failed" = 0 ] || fail "just test-js reports $failed failing"
  # node --test prefixes its console lines with "# ", so the anchors allow that prefix
  hostile_line="$(grep -E '^(# )?hostile cases: [0-9]+ dropped' "$workdir/test-js.out" | tail -1 || true)"
  accepted_line="$(grep -E '^(# )?accepted flows: [0-9]+;' "$workdir/test-js.out" | tail -1 || true)"
  [ -n "$hostile_line" ] || fail "just test-js printed no hostile cases line"
  [ -n "$accepted_line" ] || fail "just test-js printed no accepted flows line"
  dropped="$(sed -E 's/^(# )?hostile cases: ([0-9]+) dropped.*$/\2/' <<<"$hostile_line")"
  accepted="$(sed -E 's/^(# )?accepted flows: ([0-9]+);.*$/\2/' <<<"$accepted_line")"
  printf '%s\n' "$hostile_line" "$accepted_line" | sed 's/^/  /'
  clause 4 "just test-js: $passed pass, $failed fail; $dropped dropped, $accepted accepted flows"

  step "[$backend] clause 5: personal off, a company lock, an agent token, a new person's second switch"
  flag_off="$workdir/pane-flag-off" # clause 3: the same person with the project flag off
  fetch "$workdir/jar-amy" prefs-amy GET /web/me/preferences
  expect_code "$code" 200 "amy's preferences page"
  has "$workdir/prefs-amy.body" 'name="viewer_pane"' "the preferences page has no pane switch"
  local csrf_amy csrf_wren
  csrf_amy="$(csrf_of "$workdir/record-on.body")"
  [ -n "$csrf_amy" ] || fail "the page carries no CSRF token"
  fetch "$workdir/jar-amy" prefs-no-token POST /web/me/preferences -H "Origin: $TL_DEMO_URL" -d viewer_pane=off
  expect_code "$code" 403 "the preferences write without the token"
  has "$workdir/prefs-no-token.body" '"csrf_refused"' "the refusal is not csrf_refused"
  fetch "$workdir/jar-amy" prefs-off POST /web/me/preferences -H "Origin: $TL_DEMO_URL" \
    -H "X-CSRF-Token: $csrf_amy" -d viewer_pane=off
  expect_code "$code" 303 "amy's personal off"
  fetch "$workdir/jar-amy" record-amy-off GET "$record_path"
  lacks "$workdir/record-amy-off.body" 'id="tl-viewer-rail"' "amy's record page keeps the rail"
  fetch "$workdir/jar-amy" iwp-log-amy-off GET "/web/p/$PROJECT/iwps"
  lacks "$workdir/iwp-log-amy-off.body" 'id="tl-viewer-rail"' "amy's IWP log keeps the rail"
  fetch "$workdir/jar-amy" pane-amy-off GET "/web/p/$PROJECT/pane"
  [ ! -s "$workdir/pane-amy-off.body" ] || fail "amy's /pane is not empty"
  cmp -s "$workdir/pane-amy-off.body" "$flag_off.body" || fail "amy's /pane differs from the flag-off answer"
  [ "$(head_minus_date "$workdir/pane-amy-off.head")" = "$(head_minus_date "$flag_off.head")" ] \
    || fail "amy's /pane headers differ from the flag-off answer"
  sign_in "$workdir/jar-uma" uma
  expect_code "$code" 303 "the uma sign-in"
  fetch "$workdir/jar-uma" pane-uma GET "/web/p/$PROJECT/pane"
  has "$workdir/pane-uma.body" "<iframe id=\"tl-viewer-frame\"" "uma's pane changed with amy's switch"
  fetch "$workdir/jar-uma" record-uma GET "$record_path"
  has "$workdir/record-uma.body" 'id="tl-viewer-rail"' "uma's record page lost the rail"
  echo "  amy: rail gone on two pages, /pane empty and equal to the flag-off answer; uma: rail and frame kept"

  # the company lock: on, so it fixes the switch on for amy against her own off
  as ada tl config lock ui.web.viewer_pane --reason "demo: the company fixes the pane on" >/dev/null || fail "lock the pane switch"
  fetch "$workdir/jar-amy" prefs-locked POST /web/me/preferences -H "Origin: $TL_DEMO_URL" \
    -H "X-CSRF-Token: $csrf_amy" -d viewer_pane=off
  expect_code "$code" 403 "amy's write under the company lock"
  has "$workdir/prefs-locked.body" "$LOCKED" "the locked refusal has not the fixed text"
  fetch "$workdir/jar-amy" pane-locked GET "/web/p/$PROJECT/pane"
  has "$workdir/pane-locked.body" "<iframe id=\"tl-viewer-frame\"" "the company lock on did not fix the pane on for amy"
  as ada tl config lock ui.web.viewer_pane --unlock --reason "demo: the lock is over" >/dev/null || fail "unlock the pane switch"
  fetch "$workdir/jar-amy" pane-unlocked GET "/web/p/$PROJECT/pane"
  [ ! -s "$workdir/pane-unlocked.body" ] || fail "amy's /pane is not empty after the unlock"
  echo "  company lock on: amy's write refused (403, fixed text) and the frame drawn; unlocked: amy's own off applies again"

  # an agent token cannot set the switch: the agent is the 401 the walk tests name
  as demo tl admin user add triage --kind agent >/dev/null || fail "the agent account"
  token="$(as demo tl admin token issue triage --label demo 2>/dev/null)"
  [ -n "$token" ] || fail "the agent token was not issued"
  fetch "$workdir/no-jar" prefs-agent POST /web/me/preferences -H "Origin: $TL_DEMO_URL" \
    -H "Authorization: Bearer $token" -d viewer_pane=on
  expect_code "$code" 401 "an agent token on the preferences write"
  fetch "$workdir/jar-amy" pane-after-agent GET "/web/p/$PROJECT/pane"
  [ ! -s "$workdir/pane-after-agent.body" ] || fail "the agent's write changed amy's pane"
  echo "  agent token: 401 on the preferences write, amy's pane unchanged"

  # a new person: the pane on, the second switch off, so the frame says data-navigation="off"
  printf '%s\n' "a long passphrase for wren" | as demo tl admin user add wren --display-name "Wren" --password-stdin >/dev/null
  password_file wren "a long passphrase for wren"
  printf '%s\n' "a long passphrase for wren" | as wren tl login wren --password-stdin >/dev/null
  sign_in "$workdir/jar-wren" wren
  expect_code "$code" 303 "the wren sign-in"
  fetch "$workdir/jar-wren" pane-wren GET "/web/p/$PROJECT/pane"
  expect_code "$code" 200 "wren's /pane"
  has "$workdir/pane-wren.body" 'data-navigation="off"' "a new person's frame is not data-navigation=off"
  wren_before="$(cat "$workdir/pane-wren.body")"
  fetch "$workdir/jar-wren" prefs-wren GET /web/me/preferences
  csrf_wren="$(csrf_of "$workdir/prefs-wren.body")"
  [ -n "$csrf_wren" ] || fail "wren's preferences page carries no CSRF token"
  fetch "$workdir/jar-wren" prefs-nav POST /web/me/preferences -H "Origin: $TL_DEMO_URL" \
    -H "X-CSRF-Token: $csrf_wren" -d viewer_navigation=on
  expect_code "$code" 303 "wren's second switch on"
  fetch "$workdir/jar-wren" pane-wren-nav GET "/web/p/$PROJECT/pane"
  wren_after="$(cat "$workdir/pane-wren-nav.body")"
  [ "$(printf '%s' "$wren_after" | sed 's/data-navigation="on"/data-navigation="off"/')" = "$wren_before" ] \
    || fail "the second switch changed more than the navigation attribute"
  has "$workdir/pane-wren-nav.body" 'data-navigation="on"' "the second switch did not turn the attribute on"
  echo "  new person: data-navigation=off; the second switch changes only that attribute"
  clause 5 "amy's rail is gone on two pages and her /pane is empty and equal to the flag-off answer, uma is unchanged; the company lock fixes the switch (403, fixed text); the agent token is 401; wren starts with data-navigation=\"off\" and the second switch changes only that attribute"

  step "[$backend] clause 6: the models: a stored and an external model and a scope; the Models list"
  as ada tl doc register ISO-2001 --project "$PROJECT" --title "Model source document" --type ISO \
    --discipline PIP --originator "Acme Piping" >/dev/null || fail "the document of the stored model"
  out="$(as ada tl model register "Stored demo model" --project "$PROJECT" --document ISO-2001)"; echo "$out"
  STORED="$(awk '/^registered /{print $2}' <<<"$out")"
  [ -n "$STORED" ] || fail "the stored model has no id"
  out="$(as ada tl model register "External demo model" --project "$PROJECT" \
    --locator "https://models.example.test/unit-1.ifc")"; echo "$out"
  EXTERNAL="$(awk '/^registered /{print $2}' <<<"$out")"
  [ -n "$EXTERNAL" ] || fail "the external model has no id"
  as ada tl model scope add "$STORED" "Stored demo scope" --project "$PROJECT" --document ISO-2001 >/dev/null \
    || fail "the scope of the stored model"
  sign_in "$workdir/jar-ada" ada
  expect_code "$code" 303 "the ada sign-in"
  fetch "$workdir/jar-ada" models GET "/web/p/$PROJECT/models"
  expect_code "$code" 200 "the Models list"
  has "$workdir/models.body" "Stored demo model" "the Models list has not the stored model"
  has "$workdir/models.body" "External demo model" "the Models list has not the external model"
  NOTICE='external, access not enforced by the platform'
  rows_of "$workdir/models.body" | grep -F "External demo model" | grep -qF "$NOTICE" \
    || fail "the external model's row has no notice"
  rows_of "$workdir/models.body" | grep -F "Stored demo model" | grep -qF "$NOTICE" \
    && fail "the stored model's row carries the external notice"
  fetch "$workdir/jar-ada" models-unknown GET "/web/p/P777/models"
  fetch "$workdir/jar-ada" models-empty GET "/web/p/P999/models"
  expect_code "$code" 200 "the Models list of an unknown project"
  lacks "$workdir/models-empty.body" "Stored demo model" "P999 is not a project with no models"
  cmp -s "$workdir/models-unknown.body" "$workdir/models-empty.body" \
    || fail "an unknown project is not the page of a project with no models"
  clause 6 "tl model registered a stored and an external model and a scope; /web/p/$PROJECT/models lists both, the external row with \"$NOTICE\" and the stored row without; an unknown project (P777) draws the same page as a project with no models (P999); restricted-model and class checks are proved by tests (T10, T11, S5), not scripted until MOD-2"

  step "[$backend] clause 7: photos through the web route; the refusals; a punch item raised with two photos"
  fetch "$workdir/jar-uma" uma-prefs GET /web/me/preferences
  expect_code "$code" 200 "uma's preferences page"
  uma_csrf="$(csrf_of "$workdir/uma-prefs.body")"
  [ -n "$uma_csrf" ] || fail "uma's page carries no CSRF token"
  PHOTOS="$workdir/photos"
  quiet uv run python dev/demos/p2_vp2_demo.py photos "$PHOTOS" >/dev/null || fail "the photo fixtures"
  upload gif "$PHOTOS/picture.gif"
  expect_code "$code" 422 "a GIF upload"; has "$workdir/gif.body" not_an_image "a GIF was not refused as not_an_image"
  upload svg "$PHOTOS/picture.svg"
  expect_code "$code" 422 "an SVG upload"; has "$workdir/svg.body" not_an_image "an SVG was not refused as not_an_image"
  upload disguised "$PHOTOS/disguised.jpg"
  expect_code "$code" 422 "a disguised upload"; has "$workdir/disguised.body" not_an_image "a disguised file was not refused"
  upload big "$PHOTOS/too-big.jpg"
  expect_code "$code" 413 "a file over 16 MiB"
  upload first "$PHOTOS/jpeg-01.jpg"
  expect_code "$code" 201 "a JPEG upload"; FIRST="$(upload_id first)"; [ -n "$FIRST" ] || fail "no upload id"
  upload again "$PHOTOS/jpeg-01.jpg"
  expect_code "$code" 201 "the same JPEG again"
  [ "$(upload_id again)" = "$FIRST" ] || fail "the same bytes did not answer the same upload id"
  grep -q 'repeated": *true' "$workdir/again.body" || fail "the repeat is not marked repeated"
  upload second "$PHOTOS/jpeg-02.jpg"
  expect_code "$code" 201 "a second JPEG upload"; SECOND="$(upload_id second)"
  N0="$(items)"
  punch photos1 "clause7-punch-1" "" "$FIRST" "$SECOND"
  expect_code "$code" 200 "the punch item with two photos"
  [ "$(items)" = "$((N0 + 1))" ] || fail "the punch item with two photos was not written once"
  PUNCH1="$(last_item)"
  RID1="$(as ada tl record show "$PUNCH1" --project "$PROJECT" | awk '/^id:/{print $2}')"
  [ -n "$RID1" ] || fail "the punch item $PUNCH1 has no record id"
  fetch "$workdir/jar-uma" record1 GET "/web/p/$PROJECT/records/$RID1?tab=files"
  expect_code "$code" 200 "the record page of $PUNCH1"
  [ "$(count_of "/web/p/$PROJECT/files/[^\"/]*/view" "$workdir/record1.body")" = 2 ] \
    || fail "the record of $PUNCH1 does not show two photos"
  E=()
  for n in 03 04 05 06 07 08 09 10 11 12 13; do
    upload "e$n" "$PHOTOS/jpeg-$n.jpg"
    expect_code "$code" 201 "photo $n"
    E+=("$(upload_id "e$n")")
  done
  N0="$(items)"
  punch eleven "clause7-eleven" "" "${E[@]}"
  expect_code "$code" 422 "eleven photos on one form"
  has "$workdir/eleven.body" "at most 10 photos" "the eleventh photo was not refused"
  [ "$(items)" = "$N0" ] || fail "the eleven photos wrote an item"
  punch ten "clause7-ten" "" "${E[@]:0:10}"
  expect_code "$code" 200 "ten photos on one form"
  [ "$(items)" = "$((N0 + 1))" ] || fail "the ten photos did not write one item"
  as ada tl config set web.upload.held_max_count 1 --company --reason "demo: a low held bound" >/dev/null \
    || fail "lower the held bound"
  upload held "$PHOTOS/jpeg-14.jpg"
  expect_code "$code" 429 "a distinct upload over the held bound"
  has "$workdir/held.body" held_full "the held refusal is not held_full"
  [ "$(retry_after_of held)" = 1 ] || fail "the held refusal has no Retry-After"
  upload held-again "$PHOTOS/jpeg-13.jpg"
  expect_code "$code" 201 "the held upload again (a repeat is not counted)"
  [ "$(upload_id held-again)" = "${E[10]}" ] || fail "the held repeat is another upload id"
  as ada tl config set web.upload.held_max_count 100 --company --reason "demo: the held bound is restored" >/dev/null \
    || fail "restore the held bound"
  as ada tl config set web.upload.rate_per_10min 1 --company --reason "demo: a low upload rate" >/dev/null \
    || fail "lower the upload rate"
  upload rate "$PHOTOS/jpeg-15.jpg"
  expect_code "$code" 429 "an upload over the rate"
  has "$workdir/rate.body" rate_limited "the rate refusal is not rate_limited"
  [ "$(retry_after_of rate)" = 1 ] || fail "the rate refusal has no Retry-After"
  as ada tl config set web.upload.rate_per_10min 120 --company --reason "demo: the upload rate is restored" >/dev/null \
    || fail "restore the upload rate"
  curl -s -b "$workdir/jar-uma" -H "Origin: $TL_DEMO_URL" -H "X-CSRF-Token: $uma_csrf" \
    -o "$workdir/nf-upload.body" -w '%{http_code}' -F "file=@$PHOTOS/jpeg-16.jpg" \
    "$TL_DEMO_URL/web/uploads/p/-bad" >"$workdir/nf-upload.code"
  [ "$(cat "$workdir/nf-upload.code")" = 404 ] || fail "a malformed project id is not 404"
  fetch "$workdir/jar-uma" nf-models GET "/web/p/-bad/models"
  expect_code "$code" 404 "a malformed project id on the Models page"
  cmp -s "$workdir/nf-upload.body" "$workdir/nf-models.body" \
    || fail "the malformed project's 404 is not the one 404 page"
  clause 7 "photos: a GIF, an SVG and a disguised JPEG are 422 not_an_image, 16 MiB is 413; the same JPEG again is the same upload id (repeated); two photos attach to the punch item $PUNCH1 and show on its record (2 photos); eleven photos are 422 (\"at most 10 photos\"), ten are accepted; held bound: 429 held_full, rate: 429 rate_limited, both with Retry-After (settings lowered, then restored); a malformed project is the one 404 page byte for byte; the RFI form is not in (T14b not built)"

  step "[$backend] clause 8: late delivery: a create with a photo, delivered days after its Submit time"
  N0="$(items)"
  upload late1 "$PHOTOS/jpeg-16.jpg"
  expect_code "$code" 201 "the photo of the late create"; LATE1="$(upload_id late1)"
  T_48="$(quiet uv run python dev/demos/p2_vp2_demo.py stamp 48)"
  punch late-ok "late-key-1" "$T_48" "$LATE1"
  expect_code "$code" 200 "a create captured 48 hours before delivery"
  [ "$(items)" = "$((N0 + 1))" ] || fail "the late create inside the window was not written once"
  punch late-repeat "late-key-1" "$T_48" "$LATE1"
  expect_code "$code" 200 "the same Idempotency-Key again"
  [ "$(items)" = "$((N0 + 1))" ] || fail "the repeat delivery wrote a second item"
  upload late2 "$PHOTOS/jpeg-17.jpg"
  expect_code "$code" 201 "the photo of the too-late create"; LATE2="$(upload_id late2)"
  T_240="$(quiet uv run python dev/demos/p2_vp2_demo.py stamp 240)"
  punch late-old "late-key-2" "$T_240" "$LATE2"
  expect_code "$code" 409 "a create captured 240 hours before delivery"
  [ "$(refusal_of late-old)" = too_late ] || fail "the refusal is not too_late"
  has "$workdir/late-old.body" "This was raised too long ago to be accepted. Raise it again." \
    "the too_late text differs from the S9 report"
  [ "$(items)" = "$((N0 + 1))" ] || fail "the too-late create wrote an item"
  T_NOW="$(quiet uv run python dev/demos/p2_vp2_demo.py stamp 0)"
  punch late-freed "late-key-3" "$T_NOW" "$LATE2"
  expect_code "$code" 422 "the freed photo of the too-late create"
  [ "$(refusal_of late-freed)" = upload_missing ] || fail "a freed photo is not upload_missing"
  punch late-gone "late-key-4" "$T_NOW" "$LATE1"
  expect_code "$code" 422 "a create whose photo was claimed"
  [ "$(refusal_of late-gone)" = upload_missing ] || fail "a claimed photo is not upload_missing"
  has "$workdir/late-gone.body" "One of the photos is no longer available. Add it again." \
    "the upload_missing text differs from the S9 report"
  [ "$(items)" = "$((N0 + 1))" ] || fail "the refused creates wrote an item"
  clause 8 "late delivery: a create with a photo captured 48 hours before delivery is accepted and the same Idempotency-Key again writes once; captured 240 hours before it is refused whole (409 too_late, nothing written, its upload freed: a later create with it is 422 upload_missing); a create whose photo was already claimed is 422 upload_missing"

  stop_server
  drop_pg
  echo "[$backend] clauses 1-8 passed"
}

for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}; do
  run_backend "$backend"
done

echo
echo "P2-VP2 demo OK on: ${TL_DEMO_BACKENDS:-sqlite postgres}"
