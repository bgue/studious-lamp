#!/usr/bin/env bash
# `just pins` (P2-PROCESS-V3-S1): run only the pin-list tests, in one pytest session, then print the hidden-SQL headroom.
#
# The list is dev/pins.list (one test path or node id per line, `#` comments, blank lines ignored). The tests run through
# `dev/gate.sh PATHS` (one session, a heavy slot, the memory cap, .gate/part-1.log), so the exit code and the summary line
# are the gate's. Afterwards `dev/tools/hidden_sql_headroom.py` prints `hidden-sql headroom: <n> bytes` and, under 1500,
# `WARN headroom <n> < 1500` (information only: it never changes the exit code; the cap and the SQL are not touched).
#
# Usage: dev/pins.sh [--list]
#   --list   print the paths that would run and exit
# Environment: PINS_LIST overrides the list file (tests); everything dev/gate.sh reads (TL_GATE_*) applies.
# `just pins-update` regenerates what can be derived; it is run by a person, never from here or from a gate.
set -u

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2

list="${PINS_LIST:-dev/pins.list}"
if [ ! -f "$list" ]; then
  echo "pins: no list: $list" >&2
  exit 2
fi
paths=()
while IFS= read -r line; do
  line="${line%%#*}"
  line="${line#"${line%%[![:space:]]*}"}"
  line="${line%"${line##*[![:space:]]}"}"
  [ -z "$line" ] || paths+=("$line")
done <"$list"
if [ ${#paths[@]} -eq 0 ]; then
  echo "pins: the list is empty: $list" >&2
  exit 2
fi

case "${1:-}" in
  --list) printf '%s\n' "${paths[@]}"; exit 0 ;;
  '') ;;
  *) echo "usage: dev/pins.sh [--list]" >&2; exit 2 ;;
esac

started=$SECONDS
bash dev/gate.sh "${paths[@]}"
rc=$?
echo "pins: ${#paths[@]} entries, $((SECONDS - started)) s, exit $rc"
if [ "${PINS_NO_HEADROOM:-}" != 1 ]; then
  uv run python dev/tools/hidden_sql_headroom.py 2>&1 | grep -v 'UV_NATIVE_TLS' || true
fi
exit "$rc"
