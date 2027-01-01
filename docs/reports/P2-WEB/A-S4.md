# A-S4: suspend and resume a permit on the web

Deviations: the spec's web gate was replaced, on the orchestrator's instruction, by the subset below
(the full suite runs on the hosted runners). Nothing changed outside the allowed paths.

## Built
- `tl_tui/action_ui.py`: `WEB_ACTION_UI` (Suspend with a reason, Resume with a confirm), apart
  from `ACTION_UI`. `present.web_rows()`; `offered_actions` and `_gate` use it.
- `actions.py`, as the four rulings after the security review:
  - the Resume form is built from `get_permit` and `list_gas_tests` read as the person (suspend
    reason, holder, location, valid until, newest gas test, the end-of-shift line), texts from
    `permit_text`; a refused read or a version other than `?version=` is a 409 with no form;
  - its URL carries `gas=<key or none>`; a Resume without `version` or `gas` is a 422;
  - Suspend sends no version, so a stale page never refuses it; the offer and state guards stay.

## Checks on Resume
`require_version` runs in the handler, inside the command's unit of work, which is one serialised
write transaction. The gas test is compared in the same unit (`run_command`'s `before` hook), so
no test can be recorded between the compare and the append.

## Read order (ruling 4)
`pages/record.py` already reads the version before the state and the offers, so it is unchanged.
`test_the_record_page_reads_the_version_before_the_state` pins it.

## Without the word
`vera` (permits viewer) has neither act; `uma` (user) may suspend (`permits.suspend`) and may not
resume (`permits.resume`).

## Gate
- `just check`: passed.
- tl-web: every test file naming actions, `do/`, `ACTION_UI` or registers, and
  `test_web_record*.py`: 660 passed, 1 failed (`test_web_imports.py`: two `tl_core` imports in
  `actions.py`). Both are now under `TYPE_CHECKING`; after that, `just check` passed and
  `test_web_imports.py`, the new file, `test_web_actions.py` and `test_registers.py`: 68 passed.
- tl-tui `test_action_ui_pure.py` and `test_plain_walk.py`: 13 passed.
- The new file with `--adapters postgres`: 12 passed.
- Not run here: the full suite.

## Mutants (new test file)
First build: sentinel and 5/5 killed. Rulings: sentinel (gas compare always refuses) killed; 5/5
killed: Suspend needs a version; missing gas allowed; no gas compare; form ignores the version;
form shows the oldest test. No survivors.

## Open
- `WebLog.row_version` answers `None` by default. A permit log on the default `actions_for` must
  return the row's version, or Resume answers a 409 (refused, not run). Suspend works without it.
- A gas tester with no name in the project labels reads `someone`, and the gas line gives the time
  but not the date (`permit_text`).
- Demo clause 4 was not run in this piece.

## Re-check after the rulings: 2 MD, fixed by the orchestrator
- F4: a gas test line had a time but no date, so an old Pass read as today's. Fixed in `permit_text` (every screen shows the day).
- F5: a failed test recorded late with an earlier time was missed. `gas=` is now a mark of the whole set of tests, and the form lists the newest
  five. New test: `test_a_failed_test_recorded_late_with_an_earlier_time_stops_the_resume`.
