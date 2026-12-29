# P2-QUAL U4a: the instrument register and its calibration history   kind: piece   review: full + security   tier: builder

Base `p2/register` with K6 and Q3b merged. Branch `p2/register-u4a`, worktree `/home/user/wt/register-u4a`. Nothing beside it that edits `kit.yaml`. Before U4b.
Read: ADR-0050 d6 to d8; `module-kit.md`; `handlers/issue_steps.py` (`_PHOTOS_SQL`, server-chosen evidence); `quality/testing.py`.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web, `test_web_imports.py`, the kit grammar and generator. No baseline, pin or permission snapshot refreshed.

## Record `Instrument` (`quality.Instrument`), declared once in `schema/modules/quality/kit.yaml`
- `noun: instrument`, `slug: instruments`, `view_word: quality.view`, `agent_read` false, export default, `closed: [Retired]`, `while_open: [AddLink, AttachFile, link_life]`,
  `hidden: {open: ...}` company plant (*Round 2 rulings*, F9). No `SUBJECT_LINKS` row, no confidential source. Attached certificates are read by whoever reads the record.
- LinkML: new `schema/modules/quality/instrument.yaml` (imported by `module.yaml` and `events.yaml`). Class `Instrument` (`tl:table cur_quality_instrument`, `tl:offline: none`, `tl:ix_serial`):
  `id, scope, serial` (64, required), `instrument_kind` (64, required), `range_text` (120), `owner` (120, plain text), `interval_days` (integer, required), `calibrated_on, due_on, failed_on, retired_on` (date pattern), `last_seq`.
  Class `CalibrationEntry` (`tl:table cur_quality_calibration`, `tl:ix_instrument`): `id` (the event id), `scope, instrument_id, entry` (`calibration`|`failure`), `on_date, due_on, lab, certificate_no, certificate_file_id, certificate_name, note, replaced` (boolean), `seq, last_seq`.
- Workflow `schema/fixtures/workflows/quality-instrument.yaml` (`quality.instrument`, initial `Active`): `fail` [Active] to Failed; `recalibrate` [Failed] to Active; `retire` [Active, Failed] to Retired. Due and Overdue are not states.
- Number `P123-INST-0001`: a row in `numbering/patterns.yaml` ABOVE the `quality.Issue` row: `template "{project}-{type}-{seq:4}"`, `type_code: INST`, gap free.
- columns: key Number, title Name, `instrument_kind` Kind, serial Serial, state State, `calibrated_on` Calibrated, `due_on` Due, `failed_on` Failed, range_text Range, owner Owner, interval_days Interval (days), retired_on Retired.
- filters: `state`, `instrument_kind` choice; `overdue` = `[{state: Active}, {due_on: {lt: today}}]`; `never` ("Never calibrated") = `[{state: Active}, {due_on: {null: true}}]`.
- lists: `all`; `due` ("Due or overdue": `[{state: Active}, {due_on: {lte: today}}]`, order `[due_on, key]`). detail: every column. child `history`: `table: cur_quality_calibration, by: instrument_id, order: [seq]`, columns entry, on_date, due_on, lab, certificate_no, certificate_name, replaced.

## Commands (all `excluded:reserved`, never proposable)
| Command | Kind, states | Word | Inputs | Event |
|---|---|---|---|---|
| `RegisterInstrument` | create | `quality.instrument.edit` (user) | title, serial, instrument_kind, interval_days required; range_text, owner | `Instrument.Registered` (insert) |
| `EditInstrument` | act, no move, [Active, Failed] | same | serial, instrument_kind, range_text, owner, interval_days, all optional | `Instrument.Edited`, `update` with `keep_if_null` on all five |
| `RecordCalibration` | act, from [Active, Failed], `move: {Failed: recalibrate}` | `quality.instrument.calibrate` (controller) | calibrated_on, lab required; due_on, certificate_no, corrects_last (bool), note | `Instrument.Calibrated`, custom |
| `FailCalibration` | act, `move: fail` | `quality.instrument.fail` (controller) | failed_on, reason (300) required; `confirm` question | `Instrument.CalibrationFailed`, custom |
| `RetireInstrument` | act, `move: retire` | same | reason required | `Instrument.Retired`, `update` |
Event payloads carry the inputs plus computed `certificate_file_id, certificate_name` (Calibrated, Failed), `due_on` (Calibrated), `retired_on` (Retired), `at` (Calibrated, Failed: `tl:valid_time: at` = site midnight of that day, in UTC). No `feed_policy`.
The title cannot be edited (the kit has no envelope edit). A field sent empty keeps its value. A new interval applies from the next calibration.

## Rules: new `handlers/instrument.py` (hooks; refusals `PunchRuleError`, fixed texts). "Today" = `sitetime.site_day(conn, scope, ctx.now)`
- Register and Edit (`check`): `interval_days` 1 to 3660; serial unique in the project, case-insensitive (`LOWER` both sides), among instruments not Retired and not voided, itself excepted. Known limit: two writers may race on Postgres.
- Every date a real calendar date (`date.fromisoformat`), not after today.
- `RecordCalibration` (`prepare`): history = entries not `replaced`. Without `corrects_last`: `calibrated_on` >= the newest entry's `on_date` (so in Failed >= `failed_on`).
  With `corrects_last`: state Active, the newest entry is a calibration, `note` required; that entry is marked replaced and the date is held against the entry before it.
  `due_on`: empty = `calibrated_on + interval_days`; given: > `calibrated_on` and <= that sum (a certificate may shorten the interval, never extend it).
- Certificate: see *Round 2 rulings*.
- Projector: the two custom events write the row (calibration: sets `calibrated_on, due_on`, clears `failed_on`; failure: sets `failed_on`) and one history row; `replaced` is set by the calibration that corrects.
  `tables: [cur_quality_instrument, cur_quality_calibration]` on both, so a rebuild empties them. `retired_on` = today.

## Wiring
- `module.py`: one `KitHooks(commands=, events=, handlers=)` for both records, passed to `command_rows` AND to `IssueProjector(KIT, hooks)` (projectors must stay fresh per call). `names.py`: `INSTRUMENT`, in `RECORD_TYPES`;
  `actions[INSTRUMENT] = actions_hook(KIT, "Instrument")` (`tl_core.kit.offers`); `generic_commands[INSTRUMENT]` = `AddLink, AttachFile` + `LINK_LIFE`, each with `guards.not_retired_instrument`.
  `IssueProjector.apply` must pass instrument events to `KitProjector.apply`. No `SubjectLink`.
- `access-words.yaml`: the three words. `just gen`; `uv run python -m tl_api.openapi` (baseline stays).
- Surfaces: API, CLI (`tl quality ...`), terminal log, record page and forms, web the same: all from the declaration. No hand page, no new route file, no MCP tool.
- Agents: no command, no propose tool, register closed (`agent_read` false, as issues); they read what the generic record reads give. `FailCalibration` raises no issue here (U4b).
- History words for the five events in `tl_tui/record_text.py` `_EVENT_WORDS`; webhook `scenario.py` rows; `test_quality_schema.py` pins.
- `testing.py`: `INSTRUMENT_CASE` (`make` registers; `paths: {Failed: [FailCalibration]}`; `before["RecordCalibration"]` attaches a PDF; dates are functions of the world), and `kit_tests(CASE, INSTRUMENT_CASE)` in `test_issue_kit.py`.

## Lists that decide a new command (L-P2-REQ1-1; then `git grep VoidIssue` once more)
`tests/tools/proposable_exclusions.toml`; `tl-api/tests/test_api_proposals.py` (sum +5); `test_api_document_controller.py`, `test_auth_review.py`, `test_commands.py` (the three controller commands);
`tests/services/test_insp_s2_rules.py`; `quality/tests/test_module_spec.py` (counts); `tl-cli/tests/test_start_subject_check.py` (verb classes); `tests/services/test_modules_offline.py`; `tl-core/tests/auth/test_access_words.py`.
`tests/confidentiality/test_subject_depth.py`: add `quality.Instrument` to the types without a source (decided: open record).

## Old ledger
No shipped ledger holds these events: the two tables are new and empty. An existing dev database takes them with `tl projections rebuild --only quality_issue` (run it once on a pre-U4a ledger and paste the command).

## Tests (both databases; `tests/test_instruments.py`; each fails without its guard)
- Register; serial refused twice (also other case), free after Retire, same serial in a second project accepted.
- Due date: computed, shortened, longer refused; future date refused; older than newest refused; `corrects_last` replaces, keeps the file, refused in Failed and after a failure.
- Certificate: none, before the last calibration, quarantined, non-image non-PDF: refused. Newest of two is taken; a file attached after the form was drawn is never taken, on the web, the terminal, the command line and the API; no `certificate` given: refused with the name.
- Fail then calibrate: states, `failed_on` cleared, history rows; Retired takes no command and no `AttachFile`.
- `overdue` and `due` with `due_on` yesterday, today, tomorrow, none; a site zone where the UTC day differs.
- Words: reader runs nothing, user cannot calibrate or fail, agent POST refused and register answers as unknown to it; hidden and foreign ids answer as missing.
- An `Issue` raised with `about_id` = an instrument (handler call) is read by every reader (the subject projector holds a row).
## Mutants (sentinel plus 5)
Serial check counts Retired out of its filter; the given certificate is not compared with the chosen one; `due_on` upper bound dropped; `corrects_last` allowed in Failed; rebuild leaves `cur_quality_calibration`.
## Gates
`just check` (`compat --check` must pass with no update: events are new); `just gate packages/tl-modules/quality/tests tests/kit tests/confidentiality tests/services`;
`just gate packages/tl-schema/tests packages/tl-core/tests packages/tl-api/tests packages/tl-cli/tests`; `just gate packages/tl-tui/tests packages/tl-web/tests packages/tl-mcp/tests`; `just gate-pg packages/tl-modules/quality/tests`; `just pins`.
## Size and stop
About 490 hand-written production lines (schema YAML included, generated files not). Stop: past 600; the kit grammar or generator must change; a TUI snapshot, permission snapshot or baseline would change (report the lines); `hidden: open` refused by conformance.
## Owner gates (PENDING, before merge)
Schema; record type and number `INST`; three words; five command names; permission snapshot entries `RegisterInstrument, EditInstrument, RecordCalibration, FailCalibration, RetireInstrument` (the orchestrator writes them).
## Changed from the design (the code wins)
Owner is plain text, not a party reference (a kit record input refuses a company-wide party). State is a workflow, not a stored status. Surfaces are the kit's register routes, not `/quality/instruments`.
`interval_days` and dates are checked in hooks (inputs have no numeric bounds). Certificate chosen by the server (the Q3b rule: no file id on a screen). Report `docs/reports/P2-QUAL/U4a.md`, at most 60 lines.

## Round 2 rulings (security review; these replace what they contradict)
- F1 serial: the typed serial is lowered A to Z only, in Python, and compared with `LOWER(serial)`.
- F2, F11 eligible: a file of this record, available, not superseded, `image/*` or PDF, and not the certificate of a calibration entry that is not replaced. No window by time. Any eligible id is taken.
  Default (offers show and carry it): eligible and uploaded since the last entry of any kind; PDF first, then newest. None when only earlier files exist: the offer says so. Other eligible files: at most 3 "Also attached" lines, then "and N more".
  Without `certificate`: refused naming the default, else the newest eligible file; a correction also names the kept file. A file attached after the page was drawn is never taken: only the passed id is.
- F3 a correction keeps the replaced entry's file only while it is available and not superseded.
- F4 `interval_days` is on `CalibrationEntry` (null for a failure) and computed in `Instrument.Calibrated`; a correction is bounded by the replaced entry's.
- F5, F12, F14 `corrects_last` needs `expected_version`; no file is kept unless its id is passed; the offer names the kept file and its id, and with a default says which of the two the form sends.
- F6 a day before 1900-01-01 is refused as no date. F7 a said file name is plain and, past 80 characters, cut in the middle.
- F13 `certificate_name` in the event is the plain name.
- F8 `failed_on` is not before the newest entry not replaced.
- F9 company plant; its free text (name, owner, lab, note, reason) is read by every reader of the project (the declared reason is shorter: the generated line limit). `history` ends with `note`.
- F10 payload `at` of a failure is the site midnight. `effective_at` is the recording time, as for every kit event.
