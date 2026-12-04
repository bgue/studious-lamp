# P2-UX2-TW2 report: twin walk, same walk, less setup
Deviation: no item 2 change (bearer already resolved once per reader in `build_world`; the per-request token lookup is product code, left). Key-oracle test keeps its own pair (it writes). Guard is inside the walk, not a separate test.
Changes (tests/confidentiality only: `test_twin_walk.py`, `twin_world.py`, `twin_channels.py`; no product code):
1. Postgres `open_uow` made a connection per call; an autouse fixture gives each URL one pooled engine per test (dispose no-op until test end, closed after).
2. One pair of worlds per (database, group) for the session (`TwinCache`), read by the walk, the leak probes and the webhook case. Dispatch and lake sync run once per world (memoised on `World`). Worlds per database 20 -> 10 (key-oracle still builds 2). The cache requests `pg_base_url` first so the database is dropped last.
Same checks: test ids identical before/after (24 collected, sqlite+postgres, `diff` empty); SQLite results identical: 10 passed, 4 xfailed (dedup-flag, link-total, transmittal-line, feed-card-group), known-leak counts per group identical.
Pinned items per reader (api/sse/mcp/lake/cli/webhook): 1153/1/708/4/85/3 for bob, ctl, boss, amy; bot 1153/1/708/4/0/3 (sums equal the pre-change printed counts: bob+bot api 2306, mcp 1416, cli 85). The walk fails on any change, and fails if a read changes the head seq of either world.
Postgres reader `test_twin_walk[postgres-ctl]`, same box: before 405 s, after 363 s (-10%). One reader builds only its own pair, so the gain is mostly the engine reuse; the file-level gain is the 10 saved world builds (about 40 s each on Postgres; file not run on Postgres by me).
Gate: `just check` green; `just gate tests/confidentiality/test_twin_walk.py` PASS (SQLite 10 passed, 4 xfailed, 408 s).
Mutation (sqlite-amy): sentinel (pin api 1153->1152) killed; read writes a record killed; CLI command dropped killed; mcp cap 80->79 survived = not binding (no tool has more than 79 combos), no test added. 3/4 killed.
Learning: a session fixture holding Postgres worlds must be set up after the database fixture it lives in, or teardown runs against a dropped database (first run errored at teardown).

F1 (fingerprint guard): `fingerprint()` in twin_world.py counts every table's rows, head seq and lake files per world; `test_twin_walk` asserts it unchanged across the walk and an autouse fixture asserts it for every test using the shared pair. Only exemption: `lake_query.log.jsonl` (query audit log, written by design on each lake read).
Mutant: a CREATE TABLE plus INSERT in `lake_calls` makes the guard fail (killed). sqlite gate PASS (10 passed, 4 xfailed); pg not run here.
