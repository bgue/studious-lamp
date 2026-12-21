#!/usr/bin/env bash
# Group the gate parts (dev/gate.sh --list-parts) into N CI shards by test-file count; print a JSON array
# [{"id":"shard-1","parts":"tl-core tests-api ...","files":N}, ...] for the workflow matrix (P2-TOOLS-T2).
# Usage: dev/ci-shards.sh [N|auto]   (default auto: fewest shards within the budget). N: greedy, heaviest part to the lightest shard; auto: first-fit decreasing within the budget. No second part list.
# Weights, two paths (chosen in the weights block below):
#   MEASURED  $TL_CI_MEASURED (default docs/reports/P2-CI/ci-durations.txt, rows `<part> <seconds> <h|e>`), used when
#             TL_CI_DURATIONS is unset and the file exists: estimate = seconds + overhead, no scale. A part with no row
#             gets its sibling chunks' average, else files x S (S from the rows); a part `<b>-k` with no row and no
#             sibling rows takes row(<b>) / (number of parts named <b>-N) (T4a).
#   BASELINE  $TL_CI_DURATIONS (default docs/reports/P2-TOOLS/durations-baseline.txt, rows `<part> <seconds>`) when
#             TL_CI_DURATIONS is set or $TL_CI_MEASURED is missing: estimate = seconds x 3.4 + overhead. A file that
#             does not name every part falls back to test-file counts.
# Each shard prints "files" and, with durations, "seconds" (its estimate). Shards print heaviest first (ids shard-1..n
# in that order; ties keep packing order). Job timeout = step + 8; step = min(92, max(42, ceil(seconds / 40))), and 92
# for a shard holding a long part, an `e` row or a part with no row (T4a).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
n="${1:-auto}"
[[ "$n" == auto || "$n" =~ ^[1-9][0-9]*$ ]] || { echo "usage: dev/ci-shards.sh [N|auto]" >&2; exit 2; }
# Hosted-runner estimate = ceil(SCALE * baseline seconds) + OVERHEAD per part. SCALE 3.4 is the ratio measured on
# run 46363967792 (tl-core 565 s there vs 165 s in the baseline); OVERHEAD 60 s is the per-part start-up.
# `auto` picks the fewest shards whose estimate stays within BUDGET seconds (default 1500, 25 min).
scale_x10="${TL_CI_SCALE_X10:-34}"; overhead="${TL_CI_OVERHEAD:-60}"; budget="${TL_CI_BUDGET:-1500}"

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
  for d in "packages/$base/tests" "dev/${base#dev-}" "packages/tl-modules/${base#mod-}/tests" "tests/${base#tests-}"; do
    if [ -d "$d" ]; then local c; c="$(files_in "$d")"; echo $(( (c + k - 1) / k )); return; fi
  done
  echo 1
}

# Weights: MEASURED seconds (estimate = seconds + overhead, no scale) when TL_CI_DURATIONS is unset and $TL_CI_MEASURED
# (default docs/reports/P2-CI/ci-durations.txt) exists; otherwise the BASELINE path (baseline seconds x scale + overhead,
# file counts when the file is missing or incomplete). TL_CI_DURATIONS set = baseline-kind file on the baseline path.
measured_file="${TL_CI_MEASURED:-docs/reports/P2-CI/ci-durations.txt}"
measured=0
if [ -z "${TL_CI_DURATIONS:-}" ] && [ -f "$measured_file" ]; then dur_file="$measured_file"; measured=1; scale_x10=10
else dur_file="${TL_CI_DURATIONS:-docs/reports/P2-TOOLS/durations-baseline.txt}"; fi
declare -A dur estimated longp # hoisted: the no-file path reads them at the shard timeouts (F1)
use_dur=0
if [ -f "$dur_file" ]; then
  while read -r name secs flag _; do
    case "$name" in ''|'#'*) continue ;; esac
    [[ "$secs" =~ ^[0-9]+(\.[0-9]+)?$ ]] && dur[$name]="${secs%.*}"
    [ "$flag" = e ] && estimated[$name]=1
  done <"$dur_file"
  if [ "$measured" -eq 1 ]; then
    # a part with no row: its sibling chunks' average (dir-N), else files x S, S = sum of measured seconds / sum of
    # file counts over the rows (integer). No usable row or no file count: the file-count fallback below.
    declare -A sib_sum sib_n
    sum_s=0; sum_f=0
    for p in "${parts[@]}"; do
      [ -n "${dur[$p]:-}" ] || continue
      sum_s=$(( sum_s + dur[$p] )); sum_f=$(( sum_f + $(weight_of "$p") ))
      if [[ "$p" =~ ^(.*)-[0-9]+$ ]]; then
        b="${BASH_REMATCH[1]}"; sib_sum[$b]=$(( ${sib_sum[$b]:-0} + dur[$p] )); sib_n[$b]=$(( ${sib_n[$b]:-0} + 1 ))
      fi
    done
    S=0; [ "$sum_f" -gt 0 ] && S=$(( sum_s / sum_f ))
    for p in "${parts[@]}"; do
      [ -n "${dur[$p]:-}" ] && continue
      # no row: its timeout is the long one. Set before the sibling-average and `<b>` row-sharing branches below, so a
      # chunk that takes a shared whole-part row also gets 92/100: conservative on purpose (F3), not a rule of the estimate.
      longp[$p]=1
      if [[ "$p" =~ ^(.*)-[0-9]+$ ]] && [ "${sib_n[${BASH_REMATCH[1]}]:-0}" -gt 0 ]; then
        b="${BASH_REMATCH[1]}"; dur[$p]=$(( sib_sum[$b] / sib_n[$b] ))
      elif [[ "$p" =~ ^(.*)-[0-9]+$ ]] && [ -n "${dur[${BASH_REMATCH[1]}]:-}" ] && [ "${siblings[${BASH_REMATCH[1]}]:-0}" -gt 0 ]; then
        # a directory measured whole, chunked since: its row shared over the chunks
        b="${BASH_REMATCH[1]}"; dur[$p]=$(( dur[$b] / siblings[$b] ))
      elif [ "$sum_f" -gt 0 ]; then
        dur[$p]=$(( $(weight_of "$p") * S ))
      fi
    done
  else
    # a directory re-chunked since the baseline (tl-api 4 -> 8): its baseline chunks' seconds, shared evenly
    declare -A old_n old_sum
    for name in "${!dur[@]}"; do
      if [[ "$name" =~ ^(.*)-([0-9]+)$ ]] && [ -n "${siblings[${BASH_REMATCH[1]}]:-}" ]; then
        old_n[${BASH_REMATCH[1]}]=$(( ${old_n[${BASH_REMATCH[1]}]:-0} + 1 ))
        old_sum[${BASH_REMATCH[1]}]=$(( ${old_sum[${BASH_REMATCH[1]}]:-0} + ${dur[$name]} ))
      fi
    done
    for b in "${!old_n[@]}"; do
      if [ "${old_n[$b]}" -ne "${siblings[$b]}" ]; then
        for p in "${parts[@]}"; do
          [[ "$p" =~ ^$b-[0-9]+$ ]] && dur[$p]=$(( ${old_sum[$b]} / ${siblings[$b]} ))
        done
      fi
    done
    # a part split into file chunks since the baseline (tl-tui-1..4): the whole part's seconds shared evenly
    for p in "${parts[@]}"; do
      if [ -z "${dur[$p]:-}" ] && [[ "$p" =~ ^(.*)-([0-9]+)$ ]] && [ -n "${dur[${BASH_REMATCH[1]}]:-}" ]; then
        dur[$p]=$(( ${dur[${BASH_REMATCH[1]}]} / ${siblings[${BASH_REMATCH[1]}]} ))
      fi
    done
  fi
  use_dur=1
  for p in "${parts[@]}"; do [ -n "${dur[$p]:-}" ] || { use_dur=0; break; }; done
fi
plan_file="$(mktemp "${TMPDIR:-/tmp}/ci-shards.XXXXXX")" || exit 1
trap 'rm -f "$plan_file"' EXIT
declare -A fcount
for p in "${parts[@]}"; do fcount[$p]="$(weight_of "$p")"; done
for p in "${parts[@]}"; do
  if [ "$use_dur" -eq 1 ]; then printf '%s %s\n' "$(( (${dur[$p]} * scale_x10 + 9) / 10 + overhead ))" "$p"; else printf '%s %s\n' "${fcount[$p]}" "$p"; fi
done | sort -k1,1nr -k2,2 >"$plan_file"
declare -a load plist nfiles
auto=0
if [ "$n" = auto ]; then
  auto=1
  # first-fit decreasing into shards of at most BUDGET seconds (a part above the budget gets a shard of its own);
  # without durations (file counts) fall back to 11 shards
  if [ "$use_dur" -eq 1 ]; then
    n=0
    while read -r w p; do
      placed=0
      for ((i = 0; i < n; i++)); do
        if [ $(( load[i] + w )) -le "$budget" ]; then placed=1; break; fi
      done
      if [ "$placed" -eq 0 ]; then i=$n; n=$(( n + 1 )); load[i]=0; nfiles[i]=0; plist[i]=""; fi
      load[i]=$(( load[i] + w )); nfiles[i]=$(( nfiles[i] + fcount[$p] )); plist[i]+="${plist[i]:+ }$p"
    done <"$plan_file"
  else n=11; fi
fi
if [ "$auto" -eq 0 ] || [ "$use_dur" -eq 0 ]; then
  for ((i = 0; i < n; i++)); do load[i]=0; nfiles[i]=0; plist[i]=""; done
  while read -r w p; do
    best=0
    for ((i = 1; i < n; i++)); do [ "${load[i]}" -ge "${load[best]}" ] || best=$i; done
    load[best]=$(( load[best] + w )); nfiles[best]=$(( nfiles[best] + fcount[$p] )); plist[best]+="${plist[best]:+ }$p"
  done <"$plan_file"
fi

# Job timeout in minutes: 50, and 100 for a shard holding a LONG part (tests-confidentiality-paths: 85 cases, 17-24 s
# each on Postgres here, so about 35 min at this box's speed; the runner is slower). The gate step stops 8 min before.
# The step scales with the estimate (T4a): step = min(92, max(42, ceil(seconds / 40))), 92 for a long shard or one with
# an `e` / absent part; timeout = step + 8. The gate step reads step_timeout and gives each part the time left.
long_parts=" tests-confidentiality-paths tests-confidentiality-twin "
# shards heaviest first (weight = seconds, or files without durations); ties keep the packing order
mapfile -t order < <(for ((i = 0; i < n; i++)); do
  [ -n "${plist[i]}" ] || continue
  key="${nfiles[i]}"; [ "$use_dur" -eq 0 ] || key="${load[i]}"
  printf '%s %s\n' "$key" "$i"
done | sort -k1,1nr -k2,2n | awk '{print $2}')
out=""
k=0
for i in "${order[@]}"; do
  k=$((k + 1))
  base=42; step=42
  for p in ${plist[i]}; do
    if [[ "$long_parts" == *" $p "* ]] || [ -n "${estimated[$p]:-}" ] || [ -n "${longp[$p]:-}" ]; then base=92; fi
  done
  step=$base
  if [ "$use_dur" -eq 1 ]; then
    need=$(( (load[i] + 39) / 40 ))
    if [ "$need" -gt "$step" ]; then step=$need; fi
  fi
  if [ "$step" -gt 92 ]; then step=92; fi
  secs=""; [ "$use_dur" -eq 0 ] || secs=",\"seconds\":${load[i]}"
  out+="${out:+,}{\"id\":\"shard-$k\",\"parts\":\"${plist[i]}\",\"files\":${nfiles[i]}${secs},\"timeout\":$((step + 8)),\"step_timeout\":$step}"
done
printf '[%s]\n' "$out"
