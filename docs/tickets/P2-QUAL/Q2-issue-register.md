# P2-QUAL Q2: the issue register on the kit, with edit offers, files and links   kind: piece   review: full
Base `p2/register` with U1a merged. Branch `p2/qual-q2-register`, worktree `/home/user/wt/qual-q2`. Implementer: `builder`.
Beside: Q1, t2. Quality module only. Ready once U1a merges. Contract: ADR-0050; `docs/build-spec/module-kit.md`; PLANCHECK-r2 F6, F8, F9, F11.
Not touched: `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, the viewer pages of tl-web (owner's work).
Never edit `packages/tl-web/tests/test_web_imports.py`. Refresh no baseline, pin manifest or permission snapshot: list what is needed.

## Steps
1. `schema/modules/quality/kit.yaml`, record `Issue`: `slug: issues`, `view_word: quality.view`, `plural: issues`, `agent_read` stays false, export default.
   - columns: `key` Number, `title` Title, `issue_type` Type, `issue_status` Status, `stage` Stage, `severity`, `category`, `area`, `system`,
     `due_on` Due, `owner_kind` Owner kind, `raised_by` Raised by, `closed_on` Closed, `about_key: {label: About, ref_key: about_id}`,
     `steps_key: {label: Steps, ref_key: traveler_id}`. No `owner_ref` column (a person is no record: it would need an id on screen).
   - filters: `issue_type`, `issue_status`, `severity`, `category`, `about_key` (all `choice`); `overdue` = `[{issue_status: Open}, {due_on: {lt: today}}]`.
   - lists: `all`; `open` (`where: [{issue_status: Open}]`, `order: [due_on, key]`). detail: all columns.
   - `RaiseIssue.about_id`: `record: [awp.CWP, awp.IWP, awp.ScopeItem, quality.Inspection, quality.Issue, engineering.Tag,
     documents.Document, materials.StockLot, materials.Receipt, route.Traveler]` (a picker by key; the handler still decides what may be raised against).
2. `just gen`; `uv run python -m tl_api.openapi` (commit `docs/reference/openapi.json`; `openapi.baseline.json` stays).
3. `actions.py`: `issue_actions(conn, record_id, holds)` offers `EditIssue` ("Edit") when the record is a `quality.Issue`, not voided,
   `cur_quality_issue.issue_status = 'Open'` and `holds("user")`. Not `offers_for`: the envelope of an issue has no status. In `module.py`: `actions[ISSUE]`.
4. `guards.py`: `issue_open` refuses with `UnsupportedRecordTypeError("this issue is not open")` unless the row says Open.
   `module.py`: `generic_commands[ISSUE] = {"AddLink", "AttachFile"} | LINK_LIFE`, each with that guard. No `SetPsetValues`, no `VoidRecord`.
5. `testing.py` and `tests/test_issue_kit.py`: the full `kit_tests(CASE)` (replaces the single `stored_subject` check; keep the one-link test).
   `make` raises against an `awp.IWP`; an autouse fixture installs the test route `provider`. Every `exempt` entry says why.

## Tests (`tests/test_issue_register.py`; each fails without its guard)
- `AddLink` and `AttachFile` work on an Open issue and give the refusal text once Closed (walk the steps: record, confirm, verify gate, close) and no row or file is written.
- `AddLink` from an issue to a record hidden from the actor answers as a missing id.
- A controller links an open issue to a restricted record: for the lowest reader, the issue's detail, links, history and export give neither its key, title nor any value.
- Offers: Open gives Edit to a `user`, nothing to a reader; Closed gives nothing; an offered command is never refused.
- `overdue` with `due_on` yesterday, today, tomorrow and a closed yesterday: the first only. `open` omits Closed.
- Restricted root: list, total, export, picker and `about_key`/`steps_key` of the lowest reader equal a ledger without the issue.
## Mutants (sentinel plus 5)
Guard removed; `issue_actions` ignores status; `lt` to `lte`; `open` list without `where`; `AttachFile` out of the map (positive test fails).
## Stop
The suite can only pass by exempting `hidden_left_out`, `not_found`, `word_missing` or `export_gate`; history shows a key or title of the hidden link end;
a TUI snapshot, permission snapshot or baseline would have to change (report the exact lines); a change outside quality, its schema, generated files and `openapi.json`;
the compiler refuses a record type of the picker list (drop it and say which).
## Gates
`just check`; `just gate packages/tl-modules/quality/tests tests/kit tests/confidentiality tests/services packages/tl-api/tests packages/tl-cli/tests packages/tl-tui/tests packages/tl-web/tests packages/tl-mcp/tests`;
`just gate-pg packages/tl-modules/quality/tests`; `just pins`.
Report `docs/reports/P2-QUAL/Q2.md`, at most 60 lines.
