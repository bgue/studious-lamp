#!/usr/bin/env bash
# Demo for the P2-UX1 wave (screen fixes from the owner's walkthrough): one function per clause
# (clause_1 .. clause_7). A unit adds its own clause function and its number to CLAUSES; it never edits
# another unit's clause. Prints the wall time and `PASS clause N` after a real check; a failed check exits 1.
# Usage: dev/demos/P2-UX1.sh [N...]   (no argument: every clause)
# Clause 1 (U1a): a punch log and a permit record show `Maria Reyes`, never `user:mreyes`, in plain
# mode; an admin's technical mode shows the id; a person the viewer cannot name reads `someone`.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$root"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
CLAUSES=(1)
PROJECT=P123
started=$SECONDS

export TL_ENV="${TL_ENV:-dev}"
export TL_OBJECT_ROOT="$work/objects"
unset TL_SCHEMA_DIR TL_OBJECT_STORE TL_REMOTE TL_TOKEN TL_PROJECT TL_AGENT_TOKEN TL_SIM_AGENT_TOKEN

step() { printf '\n== %s\n' "$*"; }
fail() { echo "DEMO FAILED: $*" >&2; exit 1; }
pass() { echo "PASS clause $1"; }
quiet() { "$@" 2> >(grep -v 'UV_NATIVE_TLS' >&2); }
tl() { quiet uv run tl "$@"; }
as() { local who="$1"; shift; TL_SESSION_FILE="$work/session-$who.json" "$@"; }
# shellcheck source=dev/demos/permit_pack.sh
. dev/demos/permit_pack.sh
driver() { # driver MODE [ARG...]
  uv run python dev/demos/p2_ux1_demo.py "$@" 2>"$work/driver.err" \
    || { grep -v 'UV_NATIVE_TLS' "$work/driver.err" >&2; fail "a clause was not met: $*"; }
}

# --- the people and the records every clause may use (built once, on first use) -------------------------
world() {
  [ -z "${TL_DB:-}" ] || return 0
  export TL_DB="$work/ux1.db"
  tl init --dev >/dev/null 2>"$work/init.err" || { cat "$work/init.err" >&2; fail "tl init --dev"; }
  printf 'demo\n' | as demo tl login demo --password-stdin >/dev/null
  local who name role
  for entry in "ada:Ada Admin:admin" "mreyes:Maria Reyes:user" "rob:Rob Lee:user"; do
    IFS=: read -r who name role <<<"$entry"
    printf '%s\n' "a long passphrase for $who" |
      as demo tl admin user add "$who" --display-name "$name" --role "$role" --password-stdin >/dev/null
    printf '%s\n' "a long passphrase for $who" | as "$who" tl login "$who" --password-stdin >/dev/null
  done
  for who in mreyes rob; do
    for module in quality permits; do
      as ada tl admin roles grant "$who" --project "$PROJECT" --module "$module" --role superuser --reason demo >/dev/null
    done
  done
  # Rob is a member of the project, so under the default source (`members`, U1b; D8) he is named Maria.
  # Clause 1 is about the viewer who may not name her: the `admin` source names people from the accounts
  # list only, which Rob cannot read. (Clause text unchanged; the setting is the world's.)
  as ada tl config set ui.people_source admin --company >/dev/null
  as rob tl punch raise --project "$PROJECT" --subject "Gasket missing on F12" --assignee user:mreyes >/dev/null
  permit_pack mreyes ada
  as mreyes tl permit request --project "$PROJECT" --type general --area A1 --location "Pump room" \
    --description "Weld repair, rack 12" --holder "Pump crew" --from 2026-12-01 --until 2026-12-31 >/dev/null
}

clause_1() {
  step "clause 1: people by name in the punch log and the permit record"
  world
  driver clause1
  pass 1
}

for n in "${@:-${CLAUSES[@]}}"; do "clause_$n"; done
echo "P2-UX1 demo: $((SECONDS - started)) s"
