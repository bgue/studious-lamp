# P2-TOOLS-T1 · Resumable, memory-safe whole-suite gate
kind: piece · review: full · branch `p2/tools-t1-gate` · worktree `/home/user/wt/tp/t1` · base `p2/tools`
Process: `docs/build-spec/process-v3.md` section 2. Read first: `dev/gate.sh`, `/home/user/wt/tools/chunk-gate.sh` (prototype).

## Goal
`just gate` (no PATHS) survives an OOM, a kill and a restart: it runs one part per test directory, records each
green part, and a rerun skips the recorded ones. Today a whole run is lost on the first crash and a full run is
over 2 h.

## Build
1. Parts: one per directory of `ls -d packages/*/tests packages/tl-modules/*/tests tests/*/` (as now; `tests/perf`
   only when named). `packages/tl-api/tests` and `packages/tl-cli/tests` split into file chunks of about equal
   file count (4 and 5 chunks; chunk names `tl-api-1`..). `--list-parts` prints one part name per line; `--part
   <name>` runs exactly that part (T2 and T4 use both; keep PATHS behaviour unchanged).
2. Ok-keys: a green part writes `.gate/ok/<part>` holding `<git tree hash of HEAD plus the working-tree diff
   hash>:<sha256 of uv.lock>`. A rerun skips a part whose file matches and prints `part <n>: skip (ok)`. Any
   uncommitted change or new commit changes the key (whole-tree key: simple and safe; per-part narrowing is not
   asked). `--fresh` clears `.gate/ok`. A red part writes no key and its log stays in `.gate/<part>.log`.
3. Lock: one global `flock` (`/tmp/claude-0/tl-gate.lock`, `TL_GATE_LOCK` to override) around each heavy part, so
   two worktrees queue; keep the two-slot scheme of `dev/gate-changed.sh` working (it calls gate.sh, so gate.sh
   must not re-take a slot gate-changed already holds: pass `TL_GATE_LOCKED=1`).
4. Memory cap per part: `systemd-run --user --scope -p MemoryMax=6G` when it works, else `ulimit -v`; the cap is a
   variable `TL_GATE_MEM` (default 6G). A part killed by the cap prints `part n: exit 137 (memory cap)` and the
   summary says `ge` (environment), not a test failure.
5. Drop `-p no:cacheprovider` (so `--lf` works; set `--cache-dir=.gate/pytest-cache`); add `--durations=30`
   and copy the durations block of each part to `.gate/durations/<part>.txt`. The summary stays at most 40
   FAILED/ERROR lines, last line `gate: PASS|FAIL`.
6. Tests: `dev/tests/test_gate_parts.py` on a fixture repo in `tmp_path` with three tiny test dirs: skip on rerun,
   a changed file invalidates, `--list-parts` output pinned, a failing part leaves no key, `--fresh`.

## Rules
May edit `dev/gate.sh`, `justfile` (one recipe line), `dev/tests/`, `.gitignore` (`.gate/`). No change to
`dev/gate-changed.sh` beyond the lock variable. No new dependency. Never delete `/tmp/pytest-of-root`.

## Gate
`just check`; `just gate dev/tests`. Do not run the whole suite (the owner's run holds the box); show demo clauses
1-2 with the fixture. Report `docs/reports/P2-TOOLS/T1.md`, at most 15 lines. Subject `P2-TOOLS-T1:`.
