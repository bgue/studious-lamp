# P2-CI-FX1: tables that stay clipped, and form tests that fail over midnight

kind: piece | review: full | base `p2/register` | branch `p2/register-fx1`

Two faults seen in hosted run 52411277639. Neither comes from the code under test there.
**Not touched:** the model and drawing viewers (`packages/tl-modules/models/**`, `tl_core/viewer`, viewer pages), schema,
baselines, `packages/tl-web/tests/test_web_imports.py`.

## 1. A table can stay clipped (product fault)
Seen: the movement log at 170x40 drew "2026", "Rece", "WP-" for more than 5 s with room to spare, while the columns held
the right widths (10, 7, 6). Cause, by reading Textual 8.2.8 `widgets/_data_table.py`: `add_row` raises `_update_count`;
the widths are measured later, in `_on_idle` -> `_update_dimensions` / `_update_column_widths`. A paint between the two
caches cells at the width of the header (`_cell_render_cache`, `_row_render_cache`, `_line_cache`). Their keys hold no
width, and the idle step changes the widths without raising `_update_count` or clearing a cache, so the clipped cells
stay until something else changes the table.

1. First a test that shows it every time, with no timing: fill a table, render its lines before the idle step, let it
   settle, read the screen. It fails on the base.
2. One subclass of `DataTable` in `tl_tui/widgets/`, which drops the cached renders and repaints when the idle step
   changed any column's width, and does nothing when it changed none (a long list is filled in chunks: no extra
   repaint per chunk whose widths fit). Use the smallest part of the private API; name the Textual version in the comment.
3. Every `DataTable(` that `tl_tui` makes uses it. A test refuses a new plain one (as the other source-scan tests do).
   CSS type selectors and `query_one(..., DataTable)` keep working: a subclass matches both.
4. No snapshot changes. If one does, stop and report it.
5. `tl_testkit/materials/acc_t06g.py`: the comment "seen once on a hosted runner" says what it was; the check stays.

## 2. `packages/tl-modules/forms/tests/test_my_forms.py` over midnight (test fault)
`NOW`/`TODAY` are read at import; the submissions are stamped by the real clock, up to seven minutes later. Over
midnight UTC (and over 06:00 and 18:00, the shift boundaries) four tests fail. Make them independent of the time of day:
the writes and the reads use one instant. Prefer the way the repository already sets a clock for writes, if there is one;
else read the instant per test after the writes, and place the shift boundaries around it. Prove it: run the file with
the clock at 23:59:50 and at 05:59:50 and 17:59:50 UTC (a patched clock in a scratch probe is enough).
Then look for the same pattern (`NOW = datetime.now(` or `TODAY = ` from the clock at module level, compared with
records stamped by the real clock) in the other test files; fix those that are as small, list the others in the report.

## Gate
`just check`; `just gate packages/tl-tui/tests`; `just gate` of each other test directory touched; `just gate dev/tests`
if a file is added under `dev/`. One mutant: the subclass that never drops the caches must be killed by the test of 1.1.
Report `docs/reports/P2-CI/FX1.md`, at most 40 lines.
