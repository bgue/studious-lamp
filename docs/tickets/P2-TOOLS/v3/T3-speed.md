# P2-TOOLS-T3 · Faster tests
kind: piece · review: full + security · branch `p2/tools-t3-speed` · worktree `/home/user/wt/tp/t3` · base `p2/tools` (T1, T4 merged)
Process: `docs/build-spec/process-v3.md` section 2. Merges ALONE: root `conftest.py` affects every test. Owner approved (D4): pytest-xdist and pytest-timeout as test-only dev dependencies, and the durations baseline step (D3).

## Goal
Cut whole-suite time without changing what any test proves. Measure first: time one `create_schema` and list the top 10 durations from
`.gate/durations/*.txt` (T1) or `docs/reports/P2-TOOLS/durations-baseline.txt`. Choose the seam only if the numbers say it matters; put the before-times in the report.

## Build
1. Schema template, ONE seam: wrap `tl_adapters.sqlite.uow.create_schema` at configure time (conftest). `db.create_schema` calls it by module attribute, so the 260 direct `create_schema(` calls in 199 test files (outside the `db` fixture) get it too.
   Copy from the template only when the target file is absent or empty AND `registry is None`; otherwise run the real function (idempotence and `ensure_intent_column` tests keep real code).
   Template key = DDL hash + sorted registry names and versions + sqlite and Python version; built BEFORE the first test under `fcntl.flock`, published by `os.replace`; each test copies through the `sqlite3` backup API. A registry hash that differs from the key builds fresh (`use_modules`, ext_demo). Postgres path unchanged.
2. Do not cache `generate.main` (it writes files). Cache only a pure inner step, and only if the top 10 shows it; else drop and say so.
3. `pytest-timeout`: `timeout = 300`, `timeout_method = signal`; `@pytest.mark.timeout(n)` for known slow tests; `tests/perf` exempt (fixture time counts toward the first test's limit). `gate.sh` wraps each pytest in `timeout --signal=TERM <cap>`, so a blocked non-daemon thread cannot hang a part.
4. `pytest-xdist`: `-n $TL_GATE_XDIST --dist loadfile` for `packages/tl-cli`, `tl-api`, `tl-tui` only, set in `dev/gate.sh` per part. `TL_GATE_XDIST` defaults to 2, and to 1 when the second heavy slot is taken (two slots x 2 workers = four processes on four cores).
5. `pyproject.toml` dev group + `uv.lock`; APPROVALS line (owner Q1, D4) names both.

## Notes
- Template build: engines open in WAL (`sqlite/engine.py:33`). Dispose the engine and set `journal_mode=DELETE` on the temp file before `os.replace` (as `sqlite/backup.py:54`), else `-wal` stays under the temp name. Open the template read-only (`file:...?mode=ro&immutable=1`) as backup source so workers never create `-shm`. Keep it in `.gate/` (ignored; T1 tree hash unaffected). Lock-then-rename pattern: `tests/perf/test_budget.py:94`. Hash projector names per test; full DDL hash once per process. Wrap point: `sqlite/uow.py:87`; caller `db.py:199`.
- `pytest_sessionfinish` (`conftest.py:275-307`) read-merge-writes `.gate/payload-violations.txt` unlocked: add a flock.
- `conftest.py:107-121` has a SIGTERM handler: test it does not clash with SIGALRM.
- 14 module-scoped fixtures in tl-api tests are safe only under `loadfile`: assert `--dist loadfile` in a `dev/tests` test. Parametrize over a set or uuid breaks xdist collection ("different tests collected"): fix those ids. 24 TUI files use snapshots: include tl-tui in the diff, run the diff twice.
- Tests: template copy `sqlite_master` dump equals a fresh build (default and ext_demo registry); two processes racing the build leave one valid template; a write in test A is absent in test B; a sleeping test fails alone and the part summary still prints.
- Proof: serial vs `-n 2` pass-set diff (`-rA` ids, sorted) for the three directories: identical.

## Rules
May edit root `conftest.py`, `pyproject.toml`, `uv.lock`, `dev/gate.sh` (`-n`, timeout wrapper), `tests/**/conftest.py`. No test body changes except a shared-state defect the template copy exposes (list them).
Security review (Sec row): template copied never shared, no test sees another's rows, lock and rename race-free, the timeout cannot kill a part.

## Gate
`just check`; one whole-suite `just gate` through the new gate as the proof (queued behind the heavy slots); `just gate-pg tests/parity` once. Report `docs/reports/P2-TOOLS/T3.md` at most 15 lines. Subject `P2-TOOLS-T3:`.
