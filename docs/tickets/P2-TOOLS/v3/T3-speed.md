# P2-TOOLS-T3 · Faster tests
kind: piece · review: full · branch `p2/tools-t3-speed` · worktree `/home/user/wt/tp/t3` · base `p2/tools` (T1 merged)
Process: `docs/build-spec/process-v3.md` section 2. Merges ALONE: root `conftest.py` affects every test.

## Goal
Cut whole-suite time without changing what any test proves. Start from a measured list: run
`dev/gate.sh --part <name>` on the slowest directories named in `.gate/durations/*.txt` (T1 writes them; if none,
the owner's whole-suite durations report); put the top 10 before-times in the report.

## Build
1. Schema template: root `conftest.py` fixture `db` (about lines 218-222) calls `tl_adapters.db.create_schema`
   per test. Build the SQLite schema once per session into a template file (keyed by a hash of the generated
   DDL and the registry), and copy the file per test. Postgres path unchanged. A test that asks for a different
   registry or `use_modules` still builds its own. Tests must never share the copy.
2. `tl-schema generate.main` is called by several tests with identical input: cache the result per session
   (a session fixture or `functools.cache` keyed by arguments); the cache returns copies, never the shared object.
3. Per-test timeout: `pytest-timeout` with `timeout = 300` in `pyproject.toml` (`timeout_method = thread`);
   marker `@pytest.mark.timeout(n)` for known slow tests; `tests/perf` exempt.
4. `pytest-xdist` with `-n 2 --dist loadfile` for `packages/tl-cli`, `packages/tl-api`, `packages/tl-tui` only
   (set through `dev/gate.sh` per part, not global `addopts`). Prove no flakiness: each of the three directories
   passes twice in a row with `-n 2`, and the result is the same test count as serial.
5. Dependencies pytest-xdist and pytest-timeout are added to the dev group in `pyproject.toml`; `uv.lock` updated.
   An APPROVALS line (`docs/reports/APPROVALS.md`, owner Q1) names both before merge.

## Rules
May edit root `conftest.py`, `pyproject.toml`, `uv.lock`, `dev/gate.sh` (the `-n` option only), and `tests/**/conftest.py` where a
fixture depends on the per-test schema. No test body changes except to fix a shared-state defect the template copy exposes (list them).

## Gate
`just check`; whole-suite once through the new gate (`just gate`) as the unit's proof, queued behind the heavy slots;
`just gate-pg tests/parity` once. Report `docs/reports/P2-TOOLS/T3.md` at most 15 lines: before/after top 10, whole-suite time, xdist twice-green. Subject `P2-TOOLS-T3:`.
