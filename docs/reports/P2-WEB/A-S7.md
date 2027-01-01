# A-S7: the terminal record screen never says a lapsed permit is Active

Deviations: the spec's whole gates were not run (narrowed by the orchestrator; the full suite runs on
the hosted runners). `record.py` also calls the shared helper for the `since` rule.

## Done
- `permit_text`: `STATE_NOT_SHOWN`, `state_as_of`, `dates_stored_state`, used by the terminal and by
  `tl_web/pages/record.py` (same bytes on the web page).
- `record_view.py`: for `permits.Permit` the state line and the Details `Status` row are the permit
  view's state with `as of <UTC>`, or `state not shown` on a refused read. The clock is read first.
  `since` is left out beside Lapsed or no state.
- Every redraw (reload, mode switch) reads the state anew; a reload whose record read fails redraws
  the kept record too, so an old `Active` does not stay.
- A failure outside `CLIENT_ERRORS` is not caught.
- A screen left open and not redrawn keeps `Active · as of <time>`: true of that time.

## Tests
- New `packages/tl-tui/tests/test_record_permit_state.py` (11, SQLite): lapsed, Active, Suspended,
  refused, unmapped error, lapse during the read, three redraws, every tab in plain and technical.
- `just check` passed. tl-tui files naming record_view, permit_text or permits (36): 545 passed,
  23 snapshots passed. `test_web_record*.py` and `test_web_imports.py`: 147 passed.
- No existing pin or snapshot changed.

## Mutation check
Sentinel (header keeps the stored status) killed. 5/5 killed: clock after the read, Details keeps the
stored status, `since` always read, all errors swallowed, redraw keeps the old read.

## Other terminal screens that print a permit's stored state (not changed)
Paths under `packages/tl-tui/src/tl_tui/`.
- `widgets/workflow_menu.py:33`: `State: <label> (since ...)`; key `w`, also from this record screen.
- `widgets/grid.py:94` (Status column; cell text at `:150`): the records list.
- `widgets/context_panel.py:38` and `:64`: the panel beside the list.
- `widgets/palette.py:105`: search results.
- `widgets/link_picker.py:78` and `:91`: link targets.

## Blocked
Nothing.

## Open question
Should the workflow menu (`w`, a modal over this screen) show Lapsed for a permit? It needs its own
ticket: `workflow_menu.py` is outside the allowed paths.
