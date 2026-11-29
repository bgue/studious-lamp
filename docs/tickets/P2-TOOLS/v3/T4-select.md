# P2-TOOLS-T4 · File-level selection for the unit gate
kind: piece · review: full + security · branch `p2/tools-t4-select` · worktree `/home/user/wt/tp/t4` · base `p2/tools` (T1, T3 merged)
Process: `docs/build-spec/process-v3.md` rule 7. Today `dev/gate-changed.sh` picks whole test directories of touched packages.

## Goal
`just gate-changed` selects test FILES that can be affected by the diff, so a one-file change runs minutes, not the whole package directory. It must never select fewer than the always-set below.

## Build
1. `dev/tools/test_map.py` (stdlib only, run with `uv run python -I`): build an import graph of `packages/*/src`, `packages/tl-modules/*/src` and the test
   files (ast, static imports plus string imports of `tl_*` modules found by simple regex, entry-point and module-registry names counted as imports of the
   registering file); a changed source file selects every test file that imports it transitively (depth cap 6). A changed test file selects itself. Cached by tree hash in `.gate/testmap.json`.
2. Fallbacks (select the whole package directory as today): a changed `conftest.py`, `pyproject.toml`, `uv.lock`, a generated file, `schema/**`, any file the map cannot resolve, an
   unparseable file. A change under a package with no mapped test selects that package's directory.
3. Always added, for every diff including docs-only: the confidentiality walk set (the files that use `tests/confidentiality/twin_channels.py`, `tests/confidentiality/test_*walk*.py`,
   `test_hidden_sql_equal_old.py`, `test_paths_equal_old.py`) and `tests/perf` (speed budget) when it exists. These stay as today in the plan and are listed first.
4. `--dry-run` prints selected files grouped by directory and the reason for each (`changed`, `imports X`, `always`, `fallback: why`).
5. Tests `dev/tests/test_test_map.py` on a fixture repo: transitive pick, test-file pick, each fallback, and `test_walk_set_is_always_selected` over a docs-only diff, a
   diff touching only `confidentiality.py`, and a diff touching nothing mapped. This test fails if the always-set is not present in the printed plan.

## Rules
Edits `dev/gate-changed.sh`, `dev/tools/`, `dev/tests/`. Does not edit `dev/gate.sh` (T1). No new dependency (Q3).

## Gate
`just check`; `just gate dev/tests`. Security review checks: no code path lets a selection argument, env var or flag remove the always-set. Report `docs/reports/P2-TOOLS/T4.md`, at most 15 lines, with the dry-run for three diffs. Subject `P2-TOOLS-T4:`.
