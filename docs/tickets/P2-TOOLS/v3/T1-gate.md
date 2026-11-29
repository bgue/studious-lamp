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
2. Ok-keys: a green part writes `.gate/ok/<mode>/<part>` (`<mode>` = `sqlite`, `postgres` or `perf`) holding a sha256 of: the
   tree hash of the working tree INCLUDING untracked files (temporary index: `GIT_INDEX_FILE=$tmp git add -A && git write-tree`;
   `.gitignore` is respected, so `.gate/` is out), the mode, the part's full pytest argument list (xdist `-n`, `--durations`, any
   extra args), and an env allowlist: `TL_TEST_ADAPTERS`, `TL_PERF`, `TL_REQUIRE_POSTGRES`, and a hash of `TL_PG_URL` (never the
   URL). A rerun skips a part whose file matches and prints `part <n>: skip (ok)`. Any edit, new file or commit changes every
   key (whole-tree key: simple and safe; per-part narrowing is not asked). `--fresh` clears `.gate/ok`. A red part writes no
   key and its log stays in `.gate/<part>.log`. `--postgres` runs never reuse a sqlite key and the reverse.
3. Lock: reuse the existing heavy slots of `dev/gate-changed.sh` (`/tmp/claude-0/tl-heavy.lock`, `tl-heavy.2.lock`, dir
   `TL_HEAVY_LOCK_DIR`), the same fd-lock `run_heavy` logic (factor it into a sourced `dev/lib/heavy.sh` that both scripts use; no
   third lock file, so at most 2 heavy runs on the box). `gate.sh` run by `gate-changed.sh` gets `TL_GATE_LOCKED=1` and takes no slot.
4. Memory cap per part: `systemd-run --user --scope -p MemoryMax=${TL_GATE_MEM:-6G}` when it works (a cgroup caps the whole part,
   xdist workers together). No `ulimit -v` fallback (it is per process and shows as `MemoryError`, not exit 137). Without
   systemd-run the part runs uncapped. A part that exits 137 or whose log shows `MemoryError` or `Killed` prints
   `part n: exit 137 (memory)` and the summary says `ge` (environment), not a test failure.
5. Drop `-p no:cacheprovider` (so `--lf` works; set `--cache-dir=.gate/pytest-cache`); add `--durations=30`
   and copy the durations block of each part to `.gate/durations/<part>.txt`. The summary stays at most 40
   FAILED/ERROR lines, last line `gate: PASS|FAIL`.
6. Tests: `dev/tests/test_gate_parts.py` on a fixture repo in `tmp_path` with three tiny test dirs: skip on rerun, a changed
   tracked file invalidates, a NEW UNTRACKED file invalidates, a changed `TL_TEST_ADAPTERS`/`--postgres`/extra pytest arg
   invalidates, `--list-parts` output pinned, a failing part leaves no key, `--fresh`, a held heavy slot makes a second run wait.
7. Demo skeleton: T1 creates `dev/demos/P2-TOOLS.sh` (clause runner, wall-time print, `PASS clause N`) with clauses 1-2; T3-T7 and
   T2 only append their own clause function.

## Rules
May edit `dev/gate.sh`, `dev/lib/heavy.sh`, `justfile` (one recipe line), `dev/tests/`, `dev/demos/P2-TOOLS.sh`, `.gitignore` (`.gate/`). No change to
`dev/gate-changed.sh` beyond sourcing `dev/lib/heavy.sh` in place of its own `run_heavy`. No new dependency. Never delete `/tmp/pytest-of-root`.

## Gate
`just check`; `just gate dev/tests`. Do not run the whole suite (the owner's run holds the box); show demo clauses
1-2 with the fixture. Report `docs/reports/P2-TOOLS/T1.md`, at most 15 lines. Subject `P2-TOOLS-T1:`.
