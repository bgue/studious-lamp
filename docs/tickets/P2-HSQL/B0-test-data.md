# P2-HSQL B0: tests write rows the way the product does   kind: piece   review: lite

**Goal.** After piece B a record without a stored subject is hidden from everyone. Tests and helpers that write a record or a module row by hand must not depend on that being visible. This
piece merges green before B, because nothing reads the table yet.

## Build
1. `tl_testkit`: `fill_subjects(conn, ids=None)`: writes the stored subject of hand-written records from the declared columns, through the same code as the projector (piece T), never a copy of it.
   Its docstring: for rows a test writes by hand; a test that can run the command runs the command.
2. Find the places: `grep` for inserts into `cur_core_record` and into the 22 declared tables, for updates of a declared column, for `Record.Created` appended by hand for a type with a link, and
   for helpers that copy a module row. The plan check counted about 13 and 9 files (`tl-cli/tests/test_kit_group.py:107`, `tl-mcp/tests/test_kit_tools.py:100`,
   `tl-core/tests/test_channels_stopwork_confirm.py:334`, techreg `s4b_world.py:167`, `tl-tui` `test_register_flow.py:298`, `test_int_runner_access.py:262`, `tl_testkit/models/world.py`, `tests/perf/test_budget.py`).
   Each gets the real command where the test is about behaviour, else the helper.
3. **Proof that none is left:** with the prototype's statement applied in a scratch worktree (never committed), run the suites below; every failure that is test data is fixed here; the rest are listed for B.
   Of `packages/tl-modules/models/**` one file is edited, by one line (and its import): `tests/test_referrers.py`, `forge` calls `fill_subjects` for the rows it copies (owner's yes, 2026-12-26).
   Any other failure there: list it by test name with the line that would fix it, and do not edit.

## Allowed paths
`packages/*/tests/**`, `packages/tl-modules/*/tests/**` (of `models` only `test_referrers.py`, as in 3), `packages/tl-modules/*/src/**/walk_world.py` and other test worlds, `tests/**`, `packages/tl-testkit/src/**`, `dev/accept/**` only where a
gate runs it; `docs/reports/P2-HSQL/B0.md` (60 lines at most). No product code.
## Gates
`just check`; `just gate` of each changed directory; the proof runs of 3 with the prototype.
