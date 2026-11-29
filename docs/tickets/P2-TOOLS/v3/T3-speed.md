# P2-TOOLS-T3 · Faster tests
kind: piece · review: full + security · branch `p2/tools-t3-speed` · worktree `/home/user/wt/tp/t3` · base `p2/tools` (T1 merged)
Process: `docs/build-spec/process-v3.md` section 2. Merges ALONE: root `conftest.py` affects every test.

## Goal
Cut whole-suite time without changing what any test proves. Start from a measured list: run
`dev/gate.sh --part <name>` on the slowest directories named in `.gate/durations/*.txt` (T1 writes them; if none,
`docs/reports/P2-TOOLS/durations-baseline.txt`, committed by the orchestrator from `just gate --fresh` after the T1 merge); put the top 10 before-times in the report.

## Build
1. Schema template: root `conftest.py` fixture `db` (about lines 218-222) calls `tl_adapters.db.create_schema` per test. Build the SQLite
   schema once into a template file keyed by a hash of the generated DDL and the registry: built BEFORE the first test under a file lock
   (`fcntl.flock`, so xdist workers wait, not race) and published by atomic `os.replace`; each test copies it through the
   `sqlite3` backup API (never `shutil.copy`: WAL files). Each test checks its own registry hash equals the template key, else it builds
   fresh as today (`use_modules`, custom registries). Postgres path unchanged. Tests never share the copy.
2. `tl-schema generate.main`: do NOT cache `main` (it writes files; a cache would hide that side effect). Cache only the pure step it
   calls, if a seam exists (builder reports which); the cache returns copies. If no pure seam exists, drop this item and say so in the report.
3. Per-test timeout: `pytest-timeout` with `timeout = 300` and `timeout_method = signal` (thread method calls `os._exit` and kills the
   whole part and its xdist workers). Marker `@pytest.mark.timeout(n)` for known slow tests; `tests/perf` exempt.
4. `pytest-xdist` with `-n 2 --dist loadfile` for `packages/tl-cli`, `packages/tl-api`, `packages/tl-tui` only (set through `dev/gate.sh` per
   part, not global `addopts`). Proof of no leak is a serial vs `-n 2` pass-set diff (`-rA` ids, sorted): identical for each of the three
   directories (two green runs would not show order-dependent leaks). Report the diff result.
5. Dependencies pytest-xdist and pytest-timeout are added to the dev group in `pyproject.toml`; `uv.lock` updated.
   An APPROVALS line (`docs/reports/APPROVALS.md`, owner Q1) names both before merge.

## Rules
May edit root `conftest.py`, `pyproject.toml`, `uv.lock`, `dev/gate.sh` (the `-n` option only), and `tests/**/conftest.py` where a
fixture depends on the per-test schema. No test body changes except to fix a shared-state defect the template copy exposes (list them).

Security review (Sec row): the template is copied never shared, no test sees another test's rows, the lock and rename are race-free, the timeout cannot kill a part.

## Gate
`just check`; whole-suite once through the new gate (`just gate`) as the unit's proof, queued behind the heavy slots;
`just gate-pg tests/parity` once. Report `docs/reports/P2-TOOLS/T3.md` at most 15 lines: before/after top 10, whole-suite time, xdist twice-green. Subject `P2-TOOLS-T3:`.
