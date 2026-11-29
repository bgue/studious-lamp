#!/usr/bin/env bash
# `just check` guard (P2-TOOLS-T5): refuse an ADDED line `len(<registry-ish>) == N` (N >= 10) in a test
# outside tests/pins/; use `tests.pins.pin(name)` instead. Only `+` lines of the diff against the merge base
# are read. Skipped: *walk* files, status_code lines, lines listed in tests/pins/allow.txt (one
# `<exact line text> # reason` per line). Env: PIN_BASE (default: merge base with p2/tools, origin/main or HEAD~).
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo"
base="${PIN_BASE:-}"
if [ -z "$base" ]; then
  for ref in p2/tools origin/p2/tools origin/main main; do
    if git rev-parse --verify -q "$ref" >/dev/null; then base="$(git merge-base HEAD "$ref")"; break; fi
  done
fi
[ -n "$base" ] || base="HEAD"
allow="$repo/tests/pins/allow.txt"
pattern='len\([^=]*(setting|registry|select|choice|option|wheel|member|command|event|definition|key|kind)[^=]*\)[[:space:]]*==[[:space:]]*[0-9]{2,}'
bad=0
untracked="$(git ls-files --others --exclude-standard)"
added_lines() { # all lines of an untracked file, else the `+` lines against the base
  if grep -Fxq -- "$1" <<<"$untracked"; then sed 's/^/+/' "$1"; else git diff -U0 "$base" -- "$1" | grep -E '^\+' | grep -vE '^\+\+\+' || true; fi
}
allowed() { # the trimmed line is listed in allow.txt (before ` # reason`)
  [ -f "$allow" ] && grep -v '^[[:space:]]*#' "$allow" | sed -E 's/[[:space:]]+# .*$//; s/^[[:space:]]+//' | grep -Fxq -- "$1"
}
while IFS= read -r f; do
  case "$f" in tests/pins/*|*walk*) continue ;; esac
  case "$f" in *.py) ;; *) continue ;; esac
  [ -f "$f" ] || continue
  while IFS= read -r line; do
    text="${line#+}"
    grep -Eqi "$pattern" <<<"$text" || continue
    grep -q "status_code" <<<"$text" && continue
    trimmed="$(sed -E 's/^[[:space:]]+//' <<<"$text")"
    if allowed "$trimmed"; then continue; fi
    echo "check-pins: $f: added count pin, use tests.pins.pin(name): $trimmed" >&2
    bad=1
  done < <(added_lines "$f")
done < <({ git diff --name-only "$base"; echo "$untracked"; } | sort -u)
exit "$bad"
