#!/usr/bin/env bash
# Demo skeleton for P2-CI (P2-CI-T10): runs every clause script of the increment and prints one table.
# Contract: docs/tickets/P2-CI/README.md, "Demo". A clause script is `bash dev/demos/p2_ci/<unit>.sh`; it
# prints `ROW <label> | <before> | <after>` lines and ends with `PASS <unit>`; non-zero exit means FAIL.
#
#   bash dev/demos/P2-CI.sh                        every clause script, in file-name order
#   TL_DEMO_ONLY=t1,t3a bash dev/demos/P2-CI.sh    only those units
#   TL_DEMO_DIR=<dir> bash dev/demos/P2-CI.sh      clause scripts from <dir> (tests use a fixture dir)
#
# Exits 1 on any FAIL, and prints `DEMO: FAIL no clauses` when there are no clause scripts.
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
dir="${TL_DEMO_DIR:-$root/dev/demos/p2_ci}"
dir="$(cd "$dir" 2>/dev/null && pwd)" || dir=""
export BASE="${BASE:-be8d99e88}"
timeout_s=600
workdir="$(mktemp -d)"
trap 'rm -rf "$workdir"' EXIT

trim() {
  local s="$1"
  s="${s#"${s%%[![:space:]]*}"}"
  s="${s%"${s##*[![:space:]]}"}"
  printf '%s' "$s"
}

start=$(date +%s)
mapfile -t files < <(if [ -n "$dir" ]; then find "$dir" -maxdepth 1 -name '*.sh' -type f | LC_ALL=C sort; fi)
if [ "${#files[@]}" -eq 0 ]; then
  echo "DEMO: FAIL no clauses"
  exit 1
fi

only=()
if [ -n "${TL_DEMO_ONLY:-}" ]; then
  IFS=',' read -ra only <<< "$TL_DEMO_ONLY"
fi
selected=()
for f in "${files[@]}"; do
  unit="$(basename "$f" .sh)"
  if [ "${#only[@]}" -eq 0 ]; then
    selected+=("$f")
    continue
  fi
  for want in "${only[@]}"; do
    if [ "$(trim "$want")" = "$unit" ]; then
      selected+=("$f")
      break
    fi
  done
done
if [ "${#selected[@]}" -eq 0 ]; then
  echo "DEMO: FAIL no clauses"
  exit 1
fi

# One output row per table line: clause, before, after.
t_clause=()
t_before=()
t_after=()
details=()
failed=0

for f in "${selected[@]}"; do
  unit="$(basename "$f" .sh)"
  out="$workdir/$unit.out"
  timeout "$timeout_s" bash "$f" > "$out" 2>&1
  rc=$?
  last="$(grep -v '^[[:space:]]*$' "$out" | tail -n 1 | sed 's/[[:space:]]*$//')"
  # The PASS line is matched case-insensitively: t1.sh prints `PASS T1` (the ticket id).
  last="$(printf '%s' "$last" | tr '[:upper:]' '[:lower:]')"
  rows=0
  while IFS= read -r line; do
    body="${line#ROW }"
    IFS='|' read -r label before after <<< "$body"
    t_clause+=("$unit $(trim "$label")")
    t_before+=("$(trim "${before:-}")")
    t_after+=("$(trim "${after:-}")")
    rows=$((rows + 1))
  done < <(grep '^ROW ' "$out")
  want_pass="$(printf 'pass %s' "$unit" | tr '[:upper:]' '[:lower:]')"
  if [ "$rc" -ne 0 ] || [ "$last" != "$want_pass" ]; then
    failed=1
    t_clause+=("FAIL $unit")
    t_before+=("-")
    t_after+=("-")
    details+=("FAIL $unit (exit $rc, last 3 output lines):")
    while IFS= read -r line; do
      details+=("    $line")
    done < <(tail -n 3 "$out")
  elif [ "$rows" -eq 0 ]; then
    t_clause+=("$unit PASS")
    t_before+=("-")
    t_after+=("-")
  fi
done

for want in "${only[@]}"; do
  want="$(trim "$want")"
  found=0
  for f in "${selected[@]}"; do
    [ "$(basename "$f" .sh)" = "$want" ] && found=1
  done
  if [ "$found" -eq 0 ]; then
    failed=1
    t_clause+=("FAIL $want")
    t_before+=("-")
    t_after+=("-")
    details+=("FAIL $want (no clause script named $want.sh):")
  fi
done

# Column widths from the content (header included).
w1=6; w2=6; w3=5
for i in "${!t_clause[@]}"; do
  [ "${#t_clause[$i]}" -gt "$w1" ] && w1=${#t_clause[$i]}
  [ "${#t_before[$i]}" -gt "$w2" ] && w2=${#t_before[$i]}
  [ "${#t_after[$i]}" -gt "$w3" ] && w3=${#t_after[$i]}
done
printf '| %-*s | %-*s | %-*s |\n' "$w1" clause "$w2" before "$w3" after
for i in "${!t_clause[@]}"; do
  printf '| %-*s | %-*s | %-*s |\n' "$w1" "${t_clause[$i]}" "$w2" "${t_before[$i]}" "$w3" "${t_after[$i]}"
done
for line in "${details[@]+"${details[@]}"}"; do
  echo "$line"
done

end=$(date +%s)
echo "wall: $((end - start))s"
if [ "$failed" -eq 0 ]; then
  echo "DEMO: PASS"
  exit 0
fi
echo "DEMO: FAIL"
exit 1
