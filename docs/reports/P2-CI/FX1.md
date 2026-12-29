# P2-CI-FX1: tables that stay clipped, and form tests over midnight

Deviations: a new helper `tl_testkit/clock.py` (`pinned_clock`); three other test files fixed with it.

## Done
1. `tl_tui/widgets/settled_table.py` (`SettledTable`) overrides the two idle-step methods of
   Textual 8.2.8 (`_update_column_widths`, `_update_dimensions`) and drops the cached renders only
   when a width changed. Every table `tl_tui` makes uses it; `LogTable` subclasses it.
2. `test_settled_table.py` (6 tests): paint before idle, for added rows and an updated cell; no drop
   when the widths hold; type selectors; a source scan refusing a plain `DataTable`.
3. `acc_t06g.py`: the comment says what was seen; the check stays. No snapshot changed.
4. `test_my_forms.py`: one fixed instant, clock pinned by an autouse fixture. 19 passed with the
   instant at 23:59:50, 05:59:50 and 17:59:50 UTC (edited for the probe, then restored).
5. Same pattern, fixed: `test_cli_doc_rev.py`, `test_cli_transmittal.py`, scaffold
   `test_inspections_job.py`. With the instant two days back: 32 passed; with the pin removed,
   5 failed.

## Same pattern, not changed (a day change does not move their result, by reading)
- `forms/tests/test_my_forms_sources.py`: nothing stamped is compared with `TODAY`.
- `forms/tests/test_my_forms_routes.py`, `test_form_cli_distribution.py`: only "from" and "until"
  days at or before today.
- `tl-cli/tests/test_cli_file_sweep.py`: passes explicit times, hours from the grace period.
- Not tests, clock read at import: `dev/accept/P2-I4B/S1.py`, `dev/demos/p2_rt1_world.py`.

## Mutants (test_settled_table.py)
Sentinel (raise in the width read): killed. Never drop the caches: killed (the test of 1.1, the
table shows "2026"). Always drop: killed. Cell-update path not watched: killed.

## Gates
- `just check`: exit 0 (it notes a stale compat baseline; not refreshed).
- `just gate` forms, scaffold, tl-cli tests: PASS, 2507 passed.
- `just gate packages/tl-tui/tests`: PASS, 2871 passed, 2 skipped (no snapshot changed).
