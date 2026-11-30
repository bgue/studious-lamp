# P2-UX1-U5 · Small terminals: 80x24, foldable panel, one-line filter
kind: piece · review: full · branch `p2/ux1-u5-small` · worktree `/home/user/wt/ux/u5` · base `p2/ux1` (U2, U3a, U3b merged; last unit, alone in `log_screen.py` and the record base)
Process: `docs/build-spec/process-v3.md` section 2. Files: `widgets/log_screen.py`, `record_page.py`, `layout.py` (`DROP_FIRST`, `SHORTENABLE`), `keymap.py`. Demo clauses 5 and 7.

## Goal
Every log and record screen is usable at 80x24 and 120x40.

## Build
1. Pilot table at both sizes: nothing clipped, header and key bar visible, list shows at least 5 rows at 24 lines.
2. Panel `#log-panel` (`log_screen.py:149`, height 12) folds with one key (`p`); fold by HEIGHT: under 160 columns the panel is below the list (`log_text.py:16`), at 24 rows the list has exactly its 5-row minimum (`log_screen.py:146-149`). Start folded when rows < 30. State per session.
3. Filter: the `Input` at `log_screen.py:146` (height 3) becomes one line (`/ text`), giving 2 rows back; `/` opens, `Esc` clears; chips show only active key filters.
4. Rebind the three `p` owners (the log `p` binding collides with `inspection_log.py:78` Point, `movement_screen.py:54` Period, `schedule_screen.py:236` Publish): give those screens other keys, with keymap rows. A `p` LogScreen binding makes `_apply_actions` (`log_screen.py:501`) raise headless and silently drop the action live.
5. Fixed chrome and an auto-height action bar: assert the list keeps 5 rows when the bar wraps. Narrow tables use `DROP_FIRST` then `SHORTENABLE`, never wrap a row.

## Notes
`filter_bar.py` and `context_panel.py` are the main app's (`app.py:163,175`), NOT the log screen: leave them. Expect snapshot churn; list every changed snapshot (rule 12).

## Rules
No change to what a screen shows, no new read, no command change.

## Gate
`just check`; `just gate-changed`; demo clauses 5 and 7. Report `docs/reports/P2-UX1/U5.md` at most 15 lines. Subject `P2-UX1-U5:`.
