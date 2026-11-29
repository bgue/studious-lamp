# P2-UX1-U5 · Small terminals: 80x24, foldable panel, one-line filter
kind: piece · review: full · branch `p2/ux1-u5-small` · worktree `/home/user/wt/ux/u5` · base `p2/ux1` (U2, U3a, U3b merged)
Process: `docs/build-spec/process-v3.md` section 2. Files: `widgets/log_screen.py`, `filter_bar.py`, `context_panel.py`, `record_page.py`, `layout.py` (`DROP_FIRST`, `SHORTENABLE`).

## Goal
Every log and record screen is usable at 80x24. Demo clause 5.

## Build
1. Sizes: a pilot test table renders each log and each record screen at 80x24 and 120x40 and asserts nothing is clipped (every line fits the width, header and key bar visible, list shows at least 5 rows at 24 lines).
2. Panel: the context panel folds and unfolds with one key (Q3, default `p`); at width under 100 it starts folded; its state is remembered per session (not stored).
3. Filter: the filter bar becomes one line (`/ text  [state: any] [mine]`); `/` opens it, `Esc` clears it; the existing filter options remain reachable.
4. Narrow tables use `DROP_FIRST` then `SHORTENABLE` (layout.py), never wrap a table row.
5. Tests as in 1; `layout.lint` sweep still green.

## Rules
No change to what data a screen shows, no new read. Do not touch commands. Pins that break only on layout are updated and listed (rule 12).

## Gate
`just check`; `just gate-changed`; demo clauses 5 and 7 in `dev/demos/P2-UX1.sh`. Report `docs/reports/P2-UX1/U5.md` at most 15 lines. Subject `P2-UX1-U5:`.
