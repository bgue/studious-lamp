#!/usr/bin/env bash
# clock_ahead.sh DAYS [PATHS]: run the dated test files with the machine clock DAYS ahead (faketime,
# SQLite), print what fails there; run by hand at phase exit from a green tree (P2-CI-S6). No PATHS: files with
# a date from 2 months back to DAYS+5 months on. Exit 0 nothing fails, 1 something does, 2 not run.
# Limit: tests/tools/test_demo_project{,_requisitions}.py fail under faketime even at +0d (their cached
# runner), so read them as noise; check the generator itself with `python -m dev.seed.demo_project`.
set -euo pipefail
die() { echo "clock-ahead: $*" >&2; exit 2; }
days="${1:-}"
case "$days" in '' | *[!0-9]*) die "usage: dev/clock_ahead.sh DAYS [PATHS] (DAYS whole days ahead)" ;; esac
shift
command -v faketime >/dev/null || die "faketime is not installed (apt-get install faketime)"
self="${BASH_SOURCE[0]}"
case "$self" in */*) cd "${self%/*}/.." ;; *) cd .. ;; esac
python="$PWD/.venv/bin/python"
files=("$@")
if [ "${#files[@]}" -eq 0 ]; then
  first="$(date -u +%Y-%m-01)" months=""
  for ((i = -2; i <= 10#$days / 30 + 5; i++)); do
    read -r y m <<<"$(date -u -d "$first $i months" '+%Y %m')"
    months+="|$y-$m-|\\($y, $((10#$m)), "
  done
  mapfile -t files < <(git ls-files 'packages/*/test_*.py' 'tests/*test_*.py' 'dev/tests/test_*.py' |
    xargs grep -lE "${months:1}")
  [ "${#files[@]}" -gt 0 ] || { echo "clock-ahead: no dated test file"; exit 0; }
fi
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
# faketime makes time.sleep fail (EINVAL), and with it workers and child processes: every Python
# started below, children too, sleeps in select() instead
mkdir "$tmp/site"
cat >"$tmp/site/sitecustomize.py" <<'PY'
import select, time
def _sleep(d):
    if d < 0: raise ValueError("sleep length must be non-negative")
    end = time.monotonic() + d
    while (left := end - time.monotonic()) > 0: select.select([], [], [], left)
time.sleep = _sleep
PY
# one pytest session per package, as their conftest files expect
printf '%s\n' "${files[@]}" | awk -F/ '{ k = $1; if ($1 == "packages") k = k "/" $2
  if ($2 == "tl-modules") k = k "/" $3; print k "\t" $0 }' | sort >"$tmp/groups"
found=()
for group in $(cut -f1 "$tmp/groups" | uniq); do
  mapfile -t paths < <(awk -F'\t' -v g="$group" '$1 == g { print $2 }' "$tmp/groups")
  echo "clock-ahead: $group (${#paths[@]} paths)" >&2
  code=0
  PYTHONPATH="$tmp/site${PYTHONPATH:+:$PYTHONPATH}" NO_FAKE_STAT=1 FAKETIME_DONT_FAKE_MONOTONIC=1 \
    faketime -f "+${days}d" "$python" -m pytest -q -m "not requires_postgres" \
    -o "cache_dir=$tmp/cache/$group" --basetemp="$tmp/base" "${paths[@]}" >"$tmp/log" 2>&1 || code=$?
  case "$code" in 0 | 5) continue ;; 1 | 2) ;; *) die "pytest exit $code in $group" ;; esac
  last="$tmp/cache/$group/v/cache/lastfailed"
  [ -f "$last" ] || die "no result in $group: $(tail -n 1 "$tmp/log")"
  mapfile -t -O "${#found[@]}" found < <("$python" -I -c \
    'import json, sys; print(*json.load(open(sys.argv[1])), sep="\n")' "$last")
done
[ "${#found[@]}" -gt 0 ] || { echo "clock-ahead: nothing fails at +${days}d"; exit 0; }
printf '%s\n' "${found[@]:0:59}"
[ "${#found[@]}" -le 59 ] || echo "clock-ahead: and $((${#found[@]} - 59)) more"
exit 1
