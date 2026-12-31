#!/usr/bin/env bash
# Deterministic, resumable test gate. Runs the suite as sequential parts (one pytest session at a time),
# writes each part's output to .gate/<part>.log, records each green part in .gate/ok/<mode>/<part>, and
# prints a compact summary. A rerun skips the parts whose ok-key still matches (P2-TOOLS-T1).
#
# Usage: dev/gate.sh [--postgres] [--fresh] [--list-parts] [--part NAME] [PATHS...]
#   no PATHS      the whole suite, one part per test directory (the long ones split into file chunks)
#   PATHS         only those test paths (relative to the repo root), run as one part; no ok-keys
#   --part NAME   exactly that part (names from --list-parts; `tests-perf` too, mode perf)
#   --list-parts  print one part name per line and exit
#   --fresh       clear .gate/ok first
#   --postgres    also run the parity suite on Postgres (--adapters sqlite,postgres); exits 3 if not ready
# Environment: TL_GATE_PYTEST_ARGS extra pytest arguments (word-split; part of the ok-key),
#   TL_GATE_MEM memory cap per part when systemd-run works (default 6G),
#   TL_GATE_LOCKED=1 the caller holds a heavy slot (dev/gate-changed.sh), TL_HEAVY_LOCK_DIR the slot directory,
#   TL_GATE_XDIST pytest-xdist workers for tl-cli, tl-api and tl-tui parts (default 2; dev/lib/heavy.sh sets 1 when the
#   other heavy slot is taken: two slots x 2 workers = the four cores; 1 runs serially), always `--dist loadfile`
#   (module-scoped fixtures are safe only when one worker owns a file), TL_GATE_PART_CAP seconds before an outer
#   `timeout --signal=TERM` ends a part (default 3600; pytest-timeout ends a single test at 300 s, P2-TOOLS-T3).
# Ok-key (per part, P2-UX2-G1): sha256 of the tree hash of every tracked and untracked non-ignored file EXCEPT
#   (a) test_*.py files under test dirs (packages/*/tests, packages/tl-modules/*/tests, tests, dev/tests) other than
#   the directories of this part's own paths (a split directory keeps all its test_*.py in every chunk), (b) the
#   per-unit docs nothing reads: docs/reports/*/*.md, docs/memory/**, the P2-CI seed docs/reports/*/ci-durations.txt (tickets are read by
#   demos and accept scripts: kept; .github is read by tests: kept),
#   plus the mode (sqlite, postgres, perf), the part's pytest arguments and every TL_* variable (values of *URL*, *SECRET*, *TOKEN*, *KEY*, *PASSWORD* hashed).
#   So helpers, conftests, fixtures, snapshots, schema, other docs and all product files stay in every key: any such
#   change (.github included) re-runs every part, while a test edit re-runs only its own directory's parts and a
#   unit report or memory edit re-runs nothing.
#   No import-graph keying.
# Live results: each part's line ("part NAME: exit N, SUMMARY" or "skip (ok)") is printed and appended to
#   .gate/summary-live.txt (flushed) as the part ends, so a killed run still shows what passed.
# Scratch: at start, /tmp/pt-gate-<pid>-* dirs (under TMPDIR) whose pid is not alive are removed, each logged.
# Exit 0 only if every part is green (pytest exit 5, no tests collected, counts as a pass). Exit 1 on a test
# failure, 4 when a part died of memory (exit 137 or a crashed xdist worker: an environment error, `ge`), none red.
set -u

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2

usage() {
  echo "usage: dev/gate.sh [--postgres] [--fresh] [--list-parts] [--part NAME] [PATHS...]" >&2
  exit 2
}

orig_args=("$@")
postgres=0
fresh=0
list=0
targets_only=0
only=""
paths=()
while [ $# -gt 0 ]; do
  case "$1" in
    --postgres) postgres=1; shift ;;
    --fresh) fresh=1; shift ;;
    --list-parts) list=1; shift ;;
    --list-targets) targets_only=1; shift ;; # with --part: print its pytest paths and stop
    --part) [ $# -ge 2 ] || usage; only="$2"; shift 2 ;;
    --part=*) only="${1#--part=}"; shift ;;
    --parts) [ $# -ge 2 ] || usage; shift 2 ;; # kept for old callers: parts are per directory now
    --parts=*) shift ;;
    -h|--help) usage ;;
    --) shift; paths+=("$@"); break ;;
    -*) echo "gate: unknown option: $1" >&2; usage ;;
    *) paths+=("$1"); shift ;;
  esac
done
[ -z "$only" ] || [ ${#paths[@]} -eq 0 ] || { echo "gate: --part and PATHS are exclusive" >&2; usage; }

# --- the parts: name, mode and pytest targets -------------------------------------------------------------
chunks_of() { # chunks_of <dir> <n>: names of the chunks
  local i; for ((i = 1; i <= $2; i++)); do echo "$(part_name "$1")-$i"; done
}
part_name() { # part_name <dir>
  case "$1" in
    packages/tl-modules/*/tests) local m="${1#packages/tl-modules/}"; echo "mod-${m%/tests}" ;;
    packages/*/tests) local p="${1#packages/}"; echo "${p%/tests}" ;;
    tests/*) echo "tests-${1#tests/}" ;;
    *) echo "${1//\//-}" ;;
  esac
}
chunk_count() { # chunk_count <dir>: 0 when the directory is not split
  case "$1" in
    packages/tl-core/tests) echo 8 ;;
    packages/tl-api/tests) echo 8 ;;
    packages/tl-cli/tests) echo 8 ;;
    packages/tl-tui/tests) echo 4 ;;
    tests/tools) echo 4 ;;
    tests/confidentiality) echo 3 ;;
    packages/tl-modules/documents/tests) echo 2 ;;
    packages/tl-mcp/tests) echo 2 ;;
    packages/tl-modules/models/tests) echo 2 ;;
    # over 25 minutes on both adapters (run 52903287823): mod-route alone left its shard no time for the rest
    packages/tl-web/tests) echo 3 ;;
    packages/tl-modules/route/tests|packages/tl-modules/quality/tests|packages/tl-modules/awp/tests) echo 2 ;;
    packages/tl-modules/completions/tests|packages/tl-modules/techreg/tests) echo 2 ;;
    *) echo 0 ;;
  esac
}

# tests/perf runs only when named; dev/tests (the gate's own tests, the shard-coverage proof) is a part too (P2-TOOLS-TF1)
mapfile -t dirs < <(ls -d packages/*/tests packages/tl-modules/*/tests tests/*/ dev/tests 2>/dev/null | sed 's:/*$::' | grep -v '^tests/perf$')
if [ ${#dirs[@]} -eq 0 ] && [ ${#paths[@]} -eq 0 ] && [ "$list" -eq 0 ]; then
  echo "gate: no test directories found" >&2
  exit 2
fi
all_names=()
declare -A part_dir part_chunk
for d in "${dirs[@]}"; do
  n="$(chunk_count "$d")"
  if [ "$n" -gt 0 ]; then
    for ((i = 1; i <= n; i++)); do
      nm="$(part_name "$d")-$i"
      all_names+=("$nm"); part_dir[$nm]="$d"; part_chunk[$nm]="$i/$n"
    done
    if [ "$d" = packages/tl-core/tests ]; then # 427 stop-work cases, 23 min on Postgres (P2-CI-SP5): a part of its own
      all_names+=("tl-core-stopwins"); part_dir[tl-core-stopwins]="$d"; part_chunk[tl-core-stopwins]="alone:test_channels_formfill_stopwins.py"
    fi
    if [ "$d" = tests/confidentiality ]; then # one slow file is a part of its own (P2-TOOLS-T2d): see alone_file
      all_names+=("tests-confidentiality-paths"); part_dir[tests-confidentiality-paths]="$d"; part_chunk[tests-confidentiality-paths]="alone:test_paths_equal_old.py"
      # test_twin_walk: 4 cases of 450-640 s each on Postgres here (P2-TOOLS-R3): with five other files it hit the job limit
      all_names+=("tests-confidentiality-twin"); part_dir[tests-confidentiality-twin]="$d"; part_chunk[tests-confidentiality-twin]="alone:test_twin_walk.py"
    fi
  else
    nm="$(part_name "$d")"
    all_names+=("$nm"); part_dir[$nm]="$d"; part_chunk[$nm]=""
  fi
done

if [ "$list" -eq 1 ]; then
  printf '%s\n' "${all_names[@]}"
  exit 0
fi

# part_targets <name>: the pytest paths of a part (file chunks: about equal file counts, in name order,
# test files of nested directories included)
# alone_file: the test file that is a part of its own and left out of its directory's chunks. Its 85 cases
# rebuild a 70-letter world each (about 20 s on Postgres): in a chunk it outran the 50-minute job.
alone_files() {
  case "$1" in
    packages/tl-core/tests) echo test_channels_formfill_stopwins.py ;;
    tests/confidentiality) echo test_paths_equal_old.py test_twin_walk.py ;;
  esac
}
part_targets() {
  local nm="$1" d="${part_dir[$1]}" c="${part_chunk[$1]}"
  if [ -z "$c" ]; then echo "$d"; return; fi
  if [[ "$c" == alone:* ]]; then echo "$d/${c#alone:}"; return; fi
  local k="${c%/*}" n="${c#*/}" files total start end
  local skip=() a; for a in $(alone_files "$d"); do skip+=(-e "$d/$a"); done
  mapfile -t files < <(find "$d" -name 'test_*.py' 2>/dev/null | sort | { if [ ${#skip[@]} -gt 0 ]; then grep -v -x -F "${skip[@]}"; else cat; fi; })
  total=${#files[@]}
  start=$(( (k - 1) * total / n )); end=$(( k * total / n ))
  printf '%s\n' "${files[@]:start:end-start}"
}

queue=()   # entries: name, or "paths"
if [ -n "$only" ]; then
  if [ "$only" = "tests-perf" ] && [ -d tests/perf ]; then
    part_dir[tests-perf]="tests/perf"; part_chunk[tests-perf]=""
  fi
  if [ -z "${part_dir[$only]:-}" ]; then
    echo "gate: unknown part: $only (see --list-parts)" >&2
    exit 2
  fi
  queue=("$only")
elif [ ${#paths[@]} -gt 0 ]; then
  queue=("paths")
else
  queue=("${all_names[@]}")
fi

if [ "$targets_only" -eq 1 ]; then
  [ -n "$only" ] && [ -n "${part_dir[$only]:-}" ] || usage
  part_targets "$only"
  exit 0
fi

# --- the heavy slot ----------------------------------------------------------------------------------------
if [ -z "${TL_GATE_LOCKED:-}" ]; then
  # shellcheck source=lib/heavy.sh
  . dev/lib/heavy.sh
  export TL_GATE_LOCKED=1
  run_heavy bash "${BASH_SOURCE[0]}" ${orig_args[@]+"${orig_args[@]}"}
  exit $?
fi

if [ "$postgres" -eq 1 ]; then
  if ! pg_isready -h localhost -p 5432 >/dev/null 2>&1; then
    echo "postgres: not ready"
    exit 3
  fi
  export TL_REQUIRE_POSTGRES=1
  export TL_PG_URL=postgresql://postgres:postgres@localhost:5432/tl_test
fi

mkdir -p .gate
[ "$fresh" -eq 0 ] || rm -rf .gate/ok

# --- the ok-key --------------------------------------------------------------------------------------------
tree_hash() { # tree_hash <own path>...: the working tree with untracked files, ignored files and the key's
  # exclusions out (see the header), through a temporary index; the own paths keep their test_*.py files in
  local tmp rc=0 own=() a
  for a in "$@"; do if [ -d "$a" ]; then own+=(":(exclude)$a"); else own+=(":(exclude)$(dirname "$a")"); fi; done
  tmp="$(mktemp "${TMPDIR:-/tmp}/tl-gate-index.XXXXXX")" || return 1
  cp "$(git rev-parse --git-path index)" "$tmp" 2>/dev/null || true
  GIT_INDEX_FILE="$tmp" git add -A >/dev/null 2>&1 || rc=$?
  if [ "$rc" -eq 0 ]; then
    GIT_INDEX_FILE="$tmp" git rm -r -q --cached --ignore-unmatch -- \
      ':(glob)packages/*/tests/**/test_*.py' ':(glob)packages/tl-modules/*/tests/**/test_*.py' \
      ':(glob)tests/**/test_*.py' ':(glob)dev/tests/**/test_*.py' ${own[@]+"${own[@]}"} >/dev/null 2>&1 || rc=$?
  fi
  if [ "$rc" -eq 0 ]; then
    GIT_INDEX_FILE="$tmp" git rm -r -q --cached --ignore-unmatch -- \
      ':(glob)docs/reports/*/*.md' \
      ':(glob)docs/memory/**' \
      ':(glob)docs/reports/*/ci-durations.txt' >/dev/null 2>&1 || rc=$?
  fi
  [ "$rc" -eq 0 ] && GIT_INDEX_FILE="$tmp" git write-tree 2>/dev/null || rc=$?
  rm -f -- "$tmp"
  return "$rc"
}
sha() { sha256sum | cut -d' ' -f1; }
env_line() { # every TL_* variable, sorted; values of secret-looking names hashed; the gate's own knobs left out
  local name val
  while IFS= read -r name; do
    case "$name" in TL_GATE_LOCKED|TL_GATE_MEM|TL_HEAVY_LOCK_DIR|TL_GATE_XDIST|TL_GATE_PART_CAP) continue ;; esac
    val="${!name}"
    case "$name" in *URL*|*SECRET*|*TOKEN*|*KEY*|*PASSWORD*) val="sha:$(printf '%s' "$val" | sha)" ;; esac
    printf '%s=%s\n' "$name" "$val"
  done < <(compgen -e | grep '^TL_' | LC_ALL=C sort)
}

# memory cap: a cgroup scope caps the part with its xdist workers together; no per-process fallback
cap=(); nocap=0
if systemd-run --user --scope -q -p "MemoryMax=${TL_GATE_MEM:-6G}" true >/dev/null 2>&1; then
  cap=(systemd-run --user --scope -q -p "MemoryMax=${TL_GATE_MEM:-6G}")
else
  nocap=1
fi

read -r -a user_args <<<"${TL_GATE_PYTEST_ARGS:-}"
workers="${TL_GATE_XDIST:-2}"
case "$workers" in '' | *[!0-9]*) echo "gate: TL_GATE_XDIST must be a whole number" >&2; exit 2 ;; esac
part_cap="${TL_GATE_PART_CAP:-3600}"
case "$part_cap" in '' | *[!0-9]*) echo "gate: TL_GATE_PART_CAP must be whole seconds" >&2; exit 2 ;; esac
extra=()
[ "$postgres" -eq 0 ] || extra=(--adapters sqlite,postgres)

# --- scratch of dead runs, and the live summary -------------------------------------------------------------
for d in "${TMPDIR:-/tmp}"/pt-gate-[0-9]*-*; do
  [ -d "$d" ] || continue
  dpid="${d##*/pt-gate-}"; dpid="${dpid%%-*}"
  case "$dpid" in '' | *[!0-9]*) continue ;; esac
  [ ! -d "/proc/$dpid" ] || continue
  rm -rf -- "$d" && echo "gate: removed dead scratch $d"
done
live=.gate/summary-live.txt
emit() { # emit <line>: to the terminal and the live file, at once
  printf '%s\n' "$1"
  printf '%s\n' "$1" >>"$live"
}
printf '== %s gate.sh %s\n' "$(date +%T)" "${orig_args[*]:-}" >>"$live"

part_rc=(); part_label=(); part_summary=(); failures=(); verdict=0; memory=0

for nm in "${queue[@]}"; do
  if [ "$nm" = "paths" ]; then
    targets=("${paths[@]}"); label="1"; log=".gate/part-1.log"; mode=""
  else
    mapfile -t targets < <(part_targets "$nm")
    if [ "$nm" = "tests-perf" ]; then targets=(tests/perf); fi
    label="$nm"; log=".gate/$nm.log"
    mode=sqlite; [ "$postgres" -eq 0 ] || mode=postgres
    [ "$nm" != "tests-perf" ] || mode=perf
  fi
  bt="${TMPDIR:-/tmp}/pt-gate-$$-$nm"
  # a chunk runs only some of a directory's snapshot tests, so syrupy would fail it on the others' "unused"
  # snapshots (tl-tui, P2-TOOLS-T2e): chunked parts only warn; an unchunked run still fails on unused ones
  warn_unused=()
  if [ "$nm" != "paths" ] && [ -n "${part_chunk[$nm]:-}" ]; then warn_unused=(--snapshot-warn-unused); fi
  args=(-q -o cache_dir=.gate/pytest-cache --tb=line -rfE --durations=30 --basetemp="$bt"
    ${warn_unused[@]+"${warn_unused[@]}"} ${extra[@]+"${extra[@]}"} ${user_args[@]+"${user_args[@]}"} "${targets[@]}")

  keyfile=""
  if [ -n "$mode" ]; then
    th="$(tree_hash "${targets[@]}")" || th="no-tree-$$-$RANDOM"
    key="$({ printf 'tree=%s\nmode=%s\nargs=%s\n' "$th" "$mode" "${args[*]/--basetemp=*/}"; env_line; } | sha)"
    keyfile=".gate/ok/$mode/$nm"
    if [ -f "$keyfile" ] && [ "$(cat "$keyfile")" = "$key" ]; then
      emit "part $nm: skip (ok)"
      part_rc+=(0); part_label+=("$nm"); part_summary+=("skip (ok)")
      continue
    fi
    rm -f -- "$keyfile"
  fi

  # xdist (not part of the ok-key: the same tests run, only faster): only the three directories whose
  # tests are slow in process time and safe per file; `--dist loadfile` is pinned, never `load`
  par=()
  if [ "$nm" != "paths" ]; then
    case "${part_dir[$nm]}" in
      packages/tl-cli/tests|packages/tl-api/tests|packages/tl-tui/tests)
        [ "$workers" -le 1 ] || par=(-n "$workers" --dist loadfile) ;;
    esac
  fi

  rm -rf -- "$bt"
  started=$SECONDS
  # diagnostics for a stalled test (P2-UX1-UR4): the conftest writes one line per test file a worker starts and per
  # test over a minute to .gate/<part>.diag; here `free -m` before and after, and a sample every 30 s while it runs
  diag=".gate/${nm/#paths/part-1}.diag"
  { echo "== $(date +%T) attempt: free -m before part $nm (xdist workers: ${par[1]:-1})"; free -m; } >>"$diag" 2>&1
  (
    sp=""
    trap '[ -z "$sp" ] || kill "$sp" 2>/dev/null; exit 0' TERM INT
    while kill -0 "$$" 2>/dev/null; do # $$ is the gate; the loop ends with it
      echo "$(date +%T) sample $(awk '/MemAvailable/{a=$2} /SwapFree/{s=$2} END{printf "avail_mb=%d swap_free_mb=%d", a/1024, s/1024}' /proc/meminfo) load1=$(cut -d' ' -f1 /proc/loadavg)" \
        "top_rss_mb=$(ps -eo rss=,comm= --sort=-rss | head -4 | awk '{printf "%s:%d ", $2, $1/1024}')"
      sleep 30 &
      sp=$!
      wait "$sp"
    done >>"$diag" 2>&1
  ) &
  sampler=$!
  trap 'kill "$sampler" 2>/dev/null' EXIT
  trap 'kill "$sampler" 2>/dev/null; exit 143' INT TERM
  # the outer timeout ends a part whose non-daemon thread outlives a test the signal timeout stopped
  TL_GATE_DIAG="$PWD/$diag" "${cap[@]+"${cap[@]}"}" timeout --signal=TERM --kill-after=30 "$part_cap" \
    uv run pytest ${par[@]+"${par[@]}"} "${args[@]}" >"$log" 2>&1
  rc=$?
  kill "$sampler" 2>/dev/null; wait "$sampler" 2>/dev/null
  trap - EXIT INT TERM
  { echo "== $(date +%T) free -m after part $nm (exit $rc)"; free -m; } >>"$diag" 2>&1
  rm -rf -- "$bt"

  summary="$(grep -E '^(=+ )?([0-9]+ [a-z]|no tests ran)[^=]* in [0-9.]+s' "$log" | tail -n 1 \
    | sed -E 's/^=+ *//; s/ *=+ *$//')"
  [ -n "$summary" ] || summary="no pytest summary line (see $log)"

  mkdir -p .gate/durations
  dn="$nm"; [ "$nm" != "paths" ] || dn="part-1"
  sed -n '/slowest [0-9]* durations/,/^$/p' "$log" | sed '/^$/d' >".gate/durations/$dn.txt"

  # a part ended by the cap is a test verdict (red), never an environment failure: `timeout` answers 124, or
  # 137 when --kill-after had to fire; TERMed xdist workers log "crashed" and must not read as memory
  timed_out=0
  if [ "$rc" -eq 124 ] || { [ "$rc" -eq 137 ] && [ $((SECONDS - started)) -ge "$part_cap" ]; }; then
    timed_out=1
  fi
  mem=0; crash=0
  # A real FAILED/ERROR line (not xdist's own "worker crashed" line) is a test verdict whatever else the log
  # holds (P2-TOOLS-TF1). Exit 137 (SIGKILL: the OOM killer or the cgroup) or a crashed xdist worker with no
  # test verdict is `ge`; a segfault (exit 139, "signal 11", a fatal Python error) is a crash, red, not memory;
  # a test that itself raises MemoryError stays a test failure.
  real_fail=0
  if grep -E '^(FAILED|ERROR) ' "$log" | grep -qvE "worker '?gw[0-9]+'? crashed"; then real_fail=1; fi
  if [ "$timed_out" -eq 1 ]; then
    :
  elif [ "$rc" -eq 139 ] || { [ "$rc" -ne 0 ] && grep -qE "signal 11|Segmentation fault|SIGSEGV" "$log"; }; then
    crash=1
  elif [ "$rc" -eq 137 ]; then
    mem=1
  elif [ "$rc" -ne 0 ] && [ "$real_fail" -eq 0 ] && grep -qE "worker '?gw[0-9]+'? crashed|node down: Not properly terminated" "$log"; then
    mem=1
  fi
  if [ "$rc" -eq 0 ] || [ "$rc" -eq 5 ]; then
    [ -z "$keyfile" ] || { mkdir -p "$(dirname "$keyfile")"; printf '%s\n' "$key" >"$keyfile"; }
  elif [ "$mem" -eq 1 ]; then
    memory=1
  else
    verdict=1
  fi

  part_rc+=("$rc"); part_label+=("$label"); part_summary+=("$summary")
  [ "$mem" -eq 0 ] || part_summary[${#part_summary[@]}-1]="(memory) $summary"
  [ "$crash" -eq 0 ] || part_summary[${#part_summary[@]}-1]="(crash) $summary"
  [ "$timed_out" -eq 0 ] || part_summary[${#part_summary[@]}-1]="(part timeout after ${part_cap}s) $summary"
  case "${part_summary[${#part_summary[@]}-1]}" in
    "(memory) "*) emit "part $label: exit $rc (memory)" ;;
    *) emit "part $label: exit $rc, ${part_summary[${#part_summary[@]}-1]}" ;;
  esac
  while IFS= read -r line; do
    failures+=("$(printf '%s' "$line" | cut -c1-160)")
  done < <(grep -E '^(FAILED|ERROR) ' "$log")
done

nfail=${#failures[@]}
if [ "$nfail" -gt 40 ]; then
  for ((i = 0; i < 39; i++)); do echo "${failures[i]}"; done
  echo "... $((nfail - 39)) more FAILED/ERROR lines in .gate/*.log"
else
  for ((i = 0; i < nfail; i++)); do echo "${failures[i]}"; done
fi

if [ "$memory" -eq 1 ]; then
  echo "ge: a part died of memory (environment, not a test failure); rerun resumes at it, or raise TL_GATE_MEM"
fi
[ "$nocap" -eq 0 ] || echo "gate: no memory cap (systemd-run unavailable)"
if [ "$verdict" -eq 0 ] && [ "$memory" -eq 0 ]; then
  echo "gate: PASS"
  exit 0
fi
echo "gate: FAIL"
if [ "$verdict" -eq 0 ]; then exit 4; fi
exit 1
