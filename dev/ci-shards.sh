#!/usr/bin/env bash
# Group the gate parts (dev/gate.sh --list-parts) into N CI shards by test-file count; print a JSON array
# [{"id":"shard-1","parts":"tl-core tests-api ...","files":N}, ...] for the workflow matrix (P2-TOOLS-T2).
# Usage: dev/ci-shards.sh [N]   (default 11). Greedy: heaviest part to the lightest shard. No second part list.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
n="${1:-11}"
[[ "$n" =~ ^[1-9][0-9]*$ ]] || { echo "usage: dev/ci-shards.sh [N]" >&2; exit 2; }

mapfile -t parts < <(bash dev/gate.sh --list-parts)
[ ${#parts[@]} -gt 0 ] || { echo "ci-shards: no parts" >&2; exit 1; }

files_in() { find "$1" -name 'test_*.py' | wc -l; }
declare -A siblings
for p in "${parts[@]}"; do
  if [[ "$p" =~ ^(.*)-([0-9]+)$ ]]; then siblings[${BASH_REMATCH[1]}]=$(( ${siblings[${BASH_REMATCH[1]}]:-0} + 1 )); fi
done
weight_of() { # weight_of <part>: its test-file count (a chunk is its share of the directory)
  local p="$1" base="$1" k=1 d
  if [[ "$p" =~ ^(.*)-([0-9]+)$ ]] && [ -n "${siblings[${BASH_REMATCH[1]}]:-}" ]; then
    base="${BASH_REMATCH[1]}"; k="${siblings[$base]}"
  fi
  for d in "packages/$base/tests" "packages/tl-modules/${base#mod-}/tests" "tests/${base#tests-}"; do
    if [ -d "$d" ]; then local c; c="$(files_in "$d")"; echo $(( (c + k - 1) / k )); return; fi
  done
  echo 1
}

for p in "${parts[@]}"; do printf '%s %s\n' "$(weight_of "$p")" "$p"; done | sort -k1,1nr -k2,2 >"${TMPDIR:-/tmp}/ci-shards.$$"
trap 'rm -f "${TMPDIR:-/tmp}/ci-shards.$$"' EXIT
declare -a load plist
for ((i = 0; i < n; i++)); do load[i]=0; plist[i]=""; done
while read -r w p; do
  best=0
  for ((i = 1; i < n; i++)); do [ "${load[i]}" -ge "${load[best]}" ] || best=$i; done
  load[best]=$(( load[best] + w )); plist[best]+="${plist[best]:+ }$p"
done <"${TMPDIR:-/tmp}/ci-shards.$$"

out=""
for ((i = 0; i < n; i++)); do
  [ -n "${plist[i]}" ] || continue
  out+="${out:+,}{\"id\":\"shard-$((i + 1))\",\"parts\":\"${plist[i]}\",\"files\":${load[i]}}"
done
printf '[%s]\n' "$out"
