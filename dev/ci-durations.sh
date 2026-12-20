#!/usr/bin/env bash
# dev/ci-durations.sh: measured part seconds for the CI shard weights (P2-CI, T3a).
# Usage:
#   dev/ci-durations.sh --text FILE...        part lines of gate output files (- is stdin): "<part> <sec>" rows
#   dev/ci-durations.sh --logs RUN_ID         the suite job logs of a hosted run (gh api, REST), parsed as --text
#   dev/ci-durations.sh --run RUN_ID          the summary-live artifacts of a hosted run (gh run download), as --text
#   dev/ci-durations.sh --seed HOSTED LOCAL   merge two row files into the seed file, on stdout
# A part line is "part NAME: exit 0, ... in N.NNs"; a timestamp may prefix it. Other lines are ignored, all-digit names
# too (a PATHS run). A part twice keeps the larger. Seconds are whole (rounded).
# --seed keeps only the parts `dev/gate.sh --list-parts` names (TL_CI_PARTS_CMD replaces that command in tests).
# A hosted part gets "<part> <sec> h"; a part only in LOCAL gets "<part> <sec> e" with LOCAL x R, R = median of
# hosted/local over the parts in both (two decimals, then rounded). Parts in neither are left out.
# Environment: TL_CI_REPO (default bgue/studious-lamp), TL_CI_PARTS_CMD, TL_CI_SOURCE (the seed's source line).
# Exit: 0 ok, 1 finding (unreadable input, a failed gh call, no part line, no ratio for an estimate), 2 usage.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  echo "usage: dev/ci-durations.sh --text FILE... | --logs RUN_ID | --run RUN_ID | --seed HOSTED LOCAL" >&2
  exit 2
}

die() {
  echo "ci-durations: $*" >&2
  exit 1
}

# parse_text FILE...: "<part> <sec>" rows, sorted by name
parse_text() {
  local f
  for f in "$@"; do
    if [ "$f" != - ] && [ ! -r "$f" ]; then die "cannot read $f"; fi
  done
  local out
  out="$(for f in "$@"; do if [ "$f" = - ]; then cat -; else cat -- "$f"; fi; done | awk '
    {
      if (match($0, /part [^ :]+: exit 0, .* in [0-9]+(\.[0-9]+)?s/)) {
        s = substr($0, RSTART, RLENGTH)
        name = s; sub(/^part /, "", name); sub(/:.*$/, "", name)
        sec = s; sub(/^.* in /, "", sec); sub(/s$/, "", sec)
        if (name ~ /^[0-9]+$/) next
        v = int(sec + 0.5)
        if (!(name in best) || v > best[name]) best[name] = v
      }
    }
    END { for (n in best) print n, best[n] }')"
  [ -n "$out" ] || die "no part line in the input"
  printf '%s\n' "$out" | LC_ALL=C sort
}

# fetch_logs RUN_ID DIR: the suite job logs of the run into DIR
fetch_logs() {
  local run="$1" dir="$2" repo="${TL_CI_REPO:-bgue/studious-lamp}" ids id
  ids="$(gh api "repos/$repo/actions/runs/$run/jobs" --paginate \
    --jq '.jobs[] | select(.name | startswith("suite (")) | .id')" || die "gh api: the jobs of run $run failed"
  [ -n "$ids" ] || die "no suite job in run $run"
  for id in $ids; do
    gh api "repos/$repo/actions/jobs/$id/logs" >"$dir/$id.log" || die "gh api: the log of job $id failed"
  done
}

# fetch_artifacts RUN_ID DIR: the summary-live artifacts of the run into DIR
fetch_artifacts() {
  local run="$1" dir="$2" repo="${TL_CI_REPO:-bgue/studious-lamp}"
  gh run download "$run" -R "$repo" -p 'summary-live-*' -D "$dir" || die "gh run download of run $run failed"
}

seed() {
  local hosted="$1" local_rows="$2" cmd=() list
  [ -r "$hosted" ] || die "cannot read $hosted"
  [ -r "$local_rows" ] || die "cannot read $local_rows"
  read -r -a cmd <<<"${TL_CI_PARTS_CMD:-bash $here/gate.sh --list-parts}"
  list="$("${cmd[@]}")" || die "the parts command failed"
  awk -v parts="$list" -v src="${TL_CI_SOURCE:-unknown}" '
    function sortarr(a, n,   i, j, t) {
      for (i = 2; i <= n; i++) { t = a[i]; for (j = i; j > 1 && a[j-1] > t; j--) a[j] = a[j-1]; a[j] = t }
    }
    BEGIN { k = split(parts, pl, "\n"); for (i = 1; i <= k; i++) if (pl[i] != "") inlist[pl[i]] = 1 }
    /^#/ || NF < 2 || $2 !~ /^[0-9]+$/ { next }
    !($1 in inlist) { next }
    FNR == NR { if (!($1 in h) || $2 > h[$1]) h[$1] = $2; next }
    { if (!($1 in l) || $2 > l[$1]) l[$1] = $2 }
    END {
      n = 0
      for (p in h) if ((p in l) && l[p] > 0) r[++n] = h[p] / l[p]
      sortarr(r, n)
      R = "n/a"; ratio = 0
      if (n > 0) { med = (n % 2) ? r[(n + 1) / 2] : (r[n / 2] + r[n / 2 + 1]) / 2; R = sprintf("%.2f", med); ratio = R + 0 }
      m = 0
      for (p in h) names[++m] = p
      for (p in l) if (!(p in h)) {
        if (n == 0) { print "ci-durations: no part in both files, so no ratio for estimate " p > "/dev/stderr"; exit 1 }
        names[++m] = p
      }
      sortarr(names, m)
      print "# ci-durations: <part> <seconds> <h measured | e estimate>"
      print "# source: " src
      print "# ratio: " R
      for (i = 1; i <= m; i++) {
        p = names[i]
        if (p in h) print p, h[p], "h"
        else print p, int(l[p] * ratio + 0.5), "e"
      }
    }' "$hosted" "$local_rows"
}

[ $# -ge 1 ] || usage
mode="$1"
shift
case "$mode" in
  --text)
    [ $# -ge 1 ] || usage
    parse_text "$@"
    ;;
  --logs | --run)
    [ $# -eq 1 ] && [[ "$1" =~ ^[0-9]+$ ]] || usage
    work="$(mktemp -d)"
    trap 'rm -rf -- "$work"' EXIT
    if [ "$mode" = --logs ]; then
      mkdir -p "$work/logs"
      fetch_logs "$1" "$work/logs"
      parse_text "$work"/logs/*.log
    else
      mkdir -p "$work/art"
      fetch_artifacts "$1" "$work/art"
      mapfile -t files < <(find "$work/art" -name summary-live.txt | LC_ALL=C sort)
      [ ${#files[@]} -gt 0 ] || die "no summary-live.txt in run $1"
      parse_text "${files[@]}"
    fi
    ;;
  --seed)
    [ $# -eq 2 ] || usage
    seed "$1" "$2"
    ;;
  *) usage ;;
esac
