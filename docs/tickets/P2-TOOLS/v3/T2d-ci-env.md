# P2-TOOLS-T2d · the last CI-only failures (paths, snapshots, XER)
kind: piece · review: full · branch `p2/tools-t2d-ci` · base `p2/tools`. Process: `docs/build-spec/process-v3.md`.
Context: `docs/reports/P2-TOOLS/T2.md`, `T2b.md`, `T2c.md`; CI run 46418019975 (p2/tools @344b65b8); its failure list is
`/home/user/wt/tools/ci3-fails.txt` (`file :: reason`). Postgres-only access failures belong to PG1, not here.

## Failing only on the hosted runner
1. Paths: tl-web `test_web_path_log`, `test_web_wbs_log`, `test_web_stock_log`, `test_web_receipt_log`,
   `test_web_package_log`, `test_web_mto_log` fail on `'/home/user'` — a test or fixture assumes the box's home or
   worktree path. Make the tests derive paths from `tmp_path`/the repo root, never a literal home.
2. Snapshots: tl-tui `test_snapshots.py` (15), `test_snapshots_links.py` (8), `test_snapshots_settings.py` (2) fail
   with `False` — rendering differs on the runner (terminal size, fonts/glyph width, locale, TERM, timezone). Find
   the difference from the saved `.gate` logs or a CI step that prints the env; fix in CI env (e.g. LANG/LC_ALL,
   TZ, COLUMNS/LINES for Textual's pilot) or make the snapshot harness pin it. Never regenerate snapshots to pass.
3. tl-lake `test_xer` (21): `ForbiddenError` from AttachFile — check whether it is the PG1 seeding bug (then hand
   it to PG1 and say so) or env.
4. The three shards that hit the 50-minute timeout (tests-confidentiality-3, tl-api-6, tl-api-8): find the slow
   test (durations in the artifact or a `--durations` line) and split or fix; a hang needs pytest-timeout (T3).
Read the newest CI run on p2/tools first; classify anything new the same way.

## Gate
dev/tests (shards), the touched test files locally, `just check`. You cannot run Actions; push only your branch.
Report `docs/reports/P2-TOOLS/T2d.md` ≤15 lines. Prefix `P2-TOOLS-T2d:`.
