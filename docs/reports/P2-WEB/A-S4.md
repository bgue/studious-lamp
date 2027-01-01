# A-S4: suspend and resume a permit on the web

Deviations: the spec's web gate was replaced, on the orchestrator's instruction, by the subset below
(the full suite runs on the hosted runners). Nothing changed outside the allowed paths.

## Built
- `tl_tui/action_ui.py`: `WEB_ACTION_UI` (Suspend with a reason, Resume with a confirm), apart
  from `ACTION_UI`; both builds send the shown version as `expected_version`.
- `present.web_rows()`; `offered_actions` and `_gate` use it.
- `actions.py`: a `WEB_ACTION_UI` command with no readable `?version=` answers `BAD_VERSION` (422);
  the form keeps the query on its URL and asks no register options.

## The version check
`require_version` runs in the handler, inside the command's unit of work. That unit is one write
transaction, serialised (SQLite `BEGIN IMMEDIATE`, Postgres advisory ledger lock), so no write
falls between the compare and the append. The record page reads the version before the offers,
so a change in between leaves an old version, which is refused.

## Without the word
No patching needed: `vera` (permits viewer) has neither act; `uma` (user) may suspend
(`permits.suspend`) and may not resume (`permits.resume`).

## Gate
- `just check`: passed.
- tl-web: every test file naming actions, `do/`, `ACTION_UI` or registers, including the new one,
  `test_web_imports.py` and `test_web_confidentiality_walk.py`: 544 passed.
- tl-tui `test_action_ui_pure.py` and `test_plain_walk.py`: 13 passed.
- Not run here: Postgres, the full suite.

## Mutants (new test file)
Sentinel (build drops the version) killed. Killed 5/5: no missing-version refusal; guard on Resume only;
offer check removed; gate looks up `ACTION_UI` only; actions bar looks up `ACTION_UI` only.
No survivors.

## Open
- `WebLog.row_version` answers `None` by default. A permit log built on the default `actions_for`
  must also return the row's version, or both buttons answer `BAD_VERSION` (refused, not run).
  The log's `row_version` is outside this piece.
- Demo clause 4 was not run in this piece.
