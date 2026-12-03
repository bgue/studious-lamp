# P2-UX2-TH1 · shared test-helper package (DEFERRED row 34, L-P2-I3-1)
kind: piece · review: full · branch `p2/ux2-th1` · base `p2/ux2` after TW2 merges (alone: touches many test files).
Today about 60 test files reach other directories' helpers with `sys.path.insert` (materials `acc_*`, awp tests,
tl-tui fake client and Textual helpers, forms tests, `tests/ext_demo`, `dev/accept/*`). Gate keys and tool runs can
miss these hidden imports.
1. New workspace package `packages/tl-testkit` (`tl_testkit`), dev-only: in the root dev dependency group, in no
   runtime package's dependencies, not shipped. Move every helper module that a test file in ANOTHER directory imports
   into it (`tl_testkit.materials`, `.awp`, `.tui`, `.forms`, `.ext_demo`, `.accept`, ... builder's choice of names).
2. Rewrite those imports to `from tl_testkit... import ...`; delete the cross-directory `sys.path.insert` lines.
   No shims left behind. Out of scope: same-directory inserts (`Path(__file__).parent`); leave them.
3. Behaviour unchanged: same tests, same names, same counts per directory (record collected counts before/after for
   each touched test directory with `pytest --collect-only -q`; they must match).
4. Add `dev/tests/test_no_cross_dir_sys_path.py`: fails on any `sys.path.insert/append` in a test or conftest that
   points outside its own directory.
5. `dev/gate.sh` keys: `packages/tl-testkit/src` is non-test, so it is in every part's key; check `--list-parts`
   does not gain a part for it unless it has tests. Update `packages/tl-tui/README.md`/AGENTS notes that name old paths.
6. If a move needs a runtime dependency, licence, schema or core change: stop, 2 + reason.
Gate: `just check`; `just gate` per touched test directory, one at a time (never the whole suite at once); collect
counts table in the report. DEFERRED row 34 marked done; learning L-P2-I3-1 status superseded.
Report `docs/reports/P2-UX2/TH1.md` ≤20 lines, pushed. Prefix `P2-UX2-TH1:`. Hand-back ≤5 lines.
