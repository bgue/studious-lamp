# P2-QUAL U4b: the calibration block, the impact read, the calibration issue   kind: piece   review: full + security   tier: builder

Base `p2/register-u4a` @2f2d256d7 (U4a, reviewed; merged into `p2/register` meanwhile). Branch `p2/register-u4b`, worktree `/home/user/wt/register-u4b`. Read: U4a's spec and report; `handlers/inspection.py`; `handlers/issue.py`; `insp_views.py`; `tl_core/sitetime.py`.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web, `test_web_imports.py`, `co.acme.quality-routes@1.0.0`. No baseline, pin or permission snapshot refreshed. No new command.

## 0. What U4a's review changed (read its "Round 2 rulings" first)
- A failure is never dated before the newest entry not `replaced`; a certificate is any file of the instrument that no calibration in force uses; `CalibrationEntry.interval_days` exists.
- Security question 6 below reads: every file taken is of that instrument, available, not superseded, and named by the person.
- One small fix rides here (U4a F15): a file name of control characters only is stored and said as `unnamed file`, with a test.
- The quality module's kit verbs carry the register: `tl quality list-issues`, `list-instruments`. The verbs of this piece are `tl insp ...`, as written.

## 1. Setting
`schema/settings/platform.yaml`: `quality.calibration.block_mode`, `enum`, choices `[hard, soft]`, default `hard`, scopes `[platform, company, project]`, lockable, `since "0.1.0"`, placed beside `quality.inspections.required_for_iwp`.
Read with `value_of(conn, KEY, project=project_of_scope(scope))`, at record time only.

## 2. Standing of an instrument on a day: new `calibration.py`, pure over the `cur_quality_calibration` rows not `replaced`
`standing(entries, retired_on, day) -> None | "retired" | "failed" | "overdue"`, in this order:
retired when `retired_on <= day`; failed when the newest failure with `on_date <= day` has no calibration after it (greater `seq`) with `on_date <= day`; overdue when there is no calibration with `on_date <= day`,
or `day` > the `due_on` of the latest such one (by `seq`). The due day itself is good. History, not the current row: a back-dated reading is judged on its own day.

## 3. `instrument_ids` on a result
- `commands.py` `RecordInspectionResult`: `instrument_ids: list[str] = Field(default_factory=list, max_length=5)`, duplicates refused. `events.yaml` `InspectionResultRecordedPayload` gains optional `instrument_ids` (json), `reading_on`, `instrument_warnings` (json: `[{id, why}]`). Additive.
- `handle_record_inspection_result`, before any punch item or write: each id by `load_record(uow, scope, id, (INSTRUMENT,))` (hidden, foreign, other type: the missing text). `day = sitetime.site_day(conn, scope, moment)`, the moment `done_at` names.
  In `hard` mode an `accept` result with a bad instrument is refused: `<KEY> may not be used for a reading of <day>: <retired|calibration failed|calibration overdue>`.
  A `reject` or `conditional` result is never refused (it is a safety fact, as the depth rule already treats it): recorded with the warning. `soft` records every result with its warnings. Instruments are never required.
- Child table: class `InspectionInstrument` in `inspection.yaml` (`tl:table cur_quality_inspection_instrument`, `tl:ix_instrument`, `tl:ix_inspection`): `id` (`<event id>-<n>`), `scope, inspection_id, instrument_id, reading_on, warning, last_seq`.
  `InspectionProjector` writes it on `ResultRecorded`; its `ddl` and `reset` include it. An old event has no ids and writes no row.
- Old ledger: `tl projections rebuild --only quality_inspection` (creates the table; show it on a ledger written before this piece).
- Shown: `InspectionDetail.instruments` (key, name, warning; filtered with `not_hidden_each`); `tl insp show`, `inspection_page` of `inspection_text.py` (property "Instruments"), API detail. `tl insp record` takes `--instrument KEY` (repeat). `openapi.json` regenerated.
- Known limit, say it in `docs/reference/inspections.md`: the forms runner and screens send no instruments; only CLI and API do. `VerifyInspection` and `pass_gate` are unchanged.

## 4. Impact read
`calibration.impact(conn, scope, instrument_id, *, viewer=confidentiality.LOWEST, limit=50, offset=0) -> (since, until, total, rows)`.
Window: F = the newest failure; `since` = `on_date` of the last calibration before F (by `seq`; none: open); `until` = `on_date` of the first calibration after F (none: open). Never failed: `since` = the newest calibration, no `until`.
Rows: inspections with `reading_on` inside the window, both ends included: key, title, reading_on, result, state, subject key, warning. Order `reading_on, key`. `limit` 1 to 500. The class filter is inside the statement, before COUNT and LIMIT; no hidden total.
Voided records are left out. Two statements for the history and rows plus one count, never one per row.
- API `GET /quality/instruments/{key}/impact?project&limit&offset` in `routes/insp.py` (the `Reader` of `get_inspection`, word `quality.view`; agents closed: no allow line). Unknown key and hidden answer as `get_inspection`.
- CLI `tl insp impact KEY [--limit] [--offset]` in `insp_read.py`; ends with `<shown> of <total>`.
- Record page on every kit surface: `detail_sections={INSTRUMENT: "tl_mod_quality.calibration:instrument_sections"}`, a `KitSection` of the first 50 rows, columns Number, Title, Reading, Result, Warning; the note says the window and `N of M, more with: tl insp impact <KEY>`. No row: no section.
It links nothing and writes nothing (`LinkAffected` stays parked).

## 5. The failed calibration raises one issue
- `Instrument.CalibrationFailed` gains optional `issue_id`, `severity`; `FailCalibration` gains input `severity` (choices minor, major, critical; default major in `prepare`). `issue_id` is computed. History child shows nothing new.
- `handlers/instrument.py` `prepare`: ask `issue.adopted_route(scope, "calibration")` (rename of `_adopted_route`). None or two in force: `issue_id` null, the failure is still recorded (a block is a safety act).
  Else call `handle_raise_issue(ctx.uow, RaiseIssue(..., issue_type="calibration", title="Calibration failed: <KEY> <name>"[:200], description=reason, severity=..., about_id=target.id))` and return `Step(made=result.events, values={"issue_id": ...})`.
  Exactly once: `FailCalibration` takes only Active. Any other error of the raise refuses the whole command.
- `quality.Instrument` joins the `record:` list of `RaiseIssue.about_id` in `kit.yaml`, so a person can raise it by hand when no route was in force. The issue's subject is the instrument (open record); no root rule changes, no `SUBJECT_LINKS` row.
- Instrument detail shows no issue column: the issue's `raised_against` link shows on the record's Links.
- Package: new `schema/fixtures/packages/co.acme.quality-routes@1.1.0.yaml` = 1.0.0 byte for byte except `version`, `description` ("... and the calibration finding"), two forms and one route (ncr and car keep `version: 1`).
  Forms (shape of `ncr-disposition`, all fields required): `cal-impact` ("Calibration impact": `readings` text "Readings reviewed", `conclusion` text); `cal-disposition` ("Disposition of readings": `decision` choice `Readings stand|Inspect again|Raise a nonconformance`, `basis` text).
  Route `issue-calibration` v1, `applies_to {record_type: quality.Issue, subtype: calibration}`, `dial: controlled`: `impact` (evidence cal-impact v1); `disposition` (after impact, evidence cal-disposition v1, `sign: quality.issue.close`);
  `close` (after [impact, disposition], `sign: quality.issue.close`). A test publishes and adopts 1.1.0 (copy `test_quality_routes_publish.py`). 1.0.0 projects adopt it themselves.

## What happens to results already recorded or verified: nothing by itself
No hold, no reopened inspection, no passed gate undone. The impact read lists them; a person decides in the issue's `disposition` step (STATE Q18, owner).

## Tests (both databases; `tests/test_calibration_block.py`, API, CLI)
- Each standing on its day: due day, day after, never calibrated, failed then recalibrated, retired, corrected calibration; a site zone where `done_at` falls on another day than UTC.
- hard: accept refused with no punch item, no event; reject recorded with warning. soft: recorded. Setting at project over company.
- Hidden, foreign, sixth and duplicate id. Old event replay; live equals rebuild (`--only quality_inspection`, `--only quality_issue`).
- Impact: window ends; five readers on route, CLI and section, with one restricted subject: rows, total and note equal a ledger without it; paging past the end.
- Failure: one CAL issue, key `P123-CAL-0001`, traveler on the route; none without a route; walked to Closed; second fail refused; actor with `instrument.fail` only raises it.
## Mutants (sentinel plus 5)
`>` to `>=` on `due_on`; UTC day for site day; class filter after COUNT; hard mode skipped; issue raised twice or not at all when a route is in force.
## Lists (L-P2-REQ1-1)
No new command. Pins that move: settings count and catalog, event catalog, webhook scenario if it asserts payloads, `test_module_hooks_api` route set, `test_module_spec.py`, `test_api_proposals` none. `git grep required_for_iwp` for setting pins.
## Gates
`just check` (`compat --check` with no update: fields are optional); `just gate packages/tl-modules/quality/tests tests/kit tests/confidentiality tests/services`; `just gate packages/tl-modules/schemareg/tests packages/tl-schema/tests packages/tl-core/tests dev/tests`;
`just gate packages/tl-api/tests packages/tl-cli/tests packages/tl-tui/tests packages/tl-web/tests packages/tl-mcp/tests`; `just gate-pg packages/tl-modules/quality/tests`; `just pins`; `just demo P2-INSP`, `just demo P2-QUAL` once.
## Size and stop
About 500 production lines, the package YAML not counted. Past 600: stop after sections 1 to 3 (with tests and `standing`) and report; sections 4 and 5 become U4c. Also stop: a change to the route engine, the viewer filter or a baseline.
## Owner gates (PENDING)
Setting `block_mode`; event fields; the new route `GET .../impact`; publish of `co.acme.quality-routes@1.1.0`.
## Security questions for the DONE review (U4a and U4b)
1. Can a user (not controller) or an agent clear a block: calibrate, correct, edit the interval, attach a file that a controller's calibration then takes, or change the setting?
2. Does the impact read, its count, note or section tell a reader of a restricted inspection or subject, or does an agent reach it?
3. Can an accept result with a bad instrument get in under `hard`: back-dated `at`, zone edge, replaced entry, forms path, offline draft, rebuild, proposal?
4. Can a record id that is hidden, foreign or of another type be told apart through `instrument_ids` or the refusal text?
5. Does anything about a hidden record reach the CAL issue, its title or its traveler, and can the raise inside `FailCalibration` do more than the person's words allow?
6. Is every file taken as a certificate one of that instrument's, available, and unchanged since it was shown in the history?
Report `docs/reports/P2-QUAL/U4b.md`, at most 60 lines.

## Round 1 rulings (review of 3f8cfee5e: F1, F2, F3 MD; F4, F5 LO)
- **F1** `tl insp impact` refuses an agent after `enter`, with the text the kit's closed register gives (`kit_group.py` `_reading`). Test with an agent actor.
- **F2** An agent gets no instruments in an inspection: the register is closed to agents, so its keys, names and warnings are too. `instruments` is `[]` for an `agent:` caller at the three callers that serve one: API `get_inspection`, `tl_mcp/insp_tools.py`, `tl insp show`. One helper, one test per caller. A person's answer is unchanged.
  Generic record routes stay as they are (open owner question on closed modules; not this piece).
- **F3** Each failure keeps its own window, so a later failure hides no reading. `impact(..., failed_on: str | None = None)`: the failures of that day; without it, of the day of the newest failure. `since` = the last calibration before the first failure of that day (by `seq`), `until` = the first after its last failure.
  A day without a failure is refused in the module's own error style, the same on API (`?failed_on=`) and CLI (`--failed-on`). The answer also names every failure day, newest first (`failures`, API field; CLI and section only when there is more than one: `Earlier failures: <days>, with: tl insp impact <KEY> --failed-on <day>`).
  Still two statements plus one count. Tests: calibrate, read, fail, calibrate, fail again: both windows; two failures of one day; a day without one; the five readers on an earlier failure.
- **F4** An instrument that never failed: section title `Readings since calibration`, no word of doubt in the note; the route and verb descriptions say both cases.
- **F5** One case in `test_inspection_text.py` for the "Instruments" row, with and without a warning.
- `docs/reference/inspections.md` gains three lines: before the rebuild an older ledger cannot show an inspection; a reading back-dated to before a failure is recorded without a warning and is listed by the impact read; when the calibration route in force cannot be started the failure is refused with the reason.
Gates: `just check`; quality tests on both databases; the API, CLI, MCP and TUI test files touched, plus route set, verb class and MCP pins; `just gen` output committed. Two mutants: the agent check of F2 left out; `failed_on` ignored.
- After round 1: the record page keeps its section when an earlier failure exists, though the newest one has no reading.
