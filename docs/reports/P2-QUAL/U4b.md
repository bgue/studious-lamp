# P2-QUAL U4b: the calibration block, the impact read, the calibration issue

## Deviations
1. The spec gives the impact route the `Reader` of `get_inspection` and says agents are closed. That reader admits
   agents (`document.read`), so the route refuses an `agent:` caller itself (403 "not open to agents").
2. `InspectionProjector.reset` runs the generated DDL of the new table before it empties it. Without that,
   `tl projections rebuild --only quality_inspection` fails on an older ledger. Tested by dropping the table and
   rebuilding, not on a ledger written by the base code.
3. `inspection_detail` keeps two statements (a test pins it): punch keys and instruments are one `UNION ALL`.
4. The "Instruments" row (terminal page) and `Instrument` lines (`tl insp show`) appear only when a result names one.
5. `Instrument.CalibrationFailed` carries `severity` (default major) also when no issue was raised.
6. Not tested: "an actor with `instrument.fail` only raises the issue". No role holds that word without the user
   words. The raise calls the handler, which checks no word.
7. A reader who is cleared is `dora` and also the administrator (`ada`); the five-reader test treats both so.
8. Pins and tests outside the piece's own file moved: settings keys (95 to 96, two settings tests and the manifest),
   route order, event field pin, CLI verb class (`insp impact`), twin walk API calls 1307 to 1308 (the new GET),
   `Site` in `test_issue_step_acts.py` takes the package to load.

## Built
Setting `quality.calibration.block_mode`; `calibration.py` (`standing`, `impact`, page section);
`instrument_ids` on a result with table `cur_quality_inspection_instrument`; `--instrument`; `tl insp impact`;
`GET /quality/instruments/{key}/impact`; the CAL issue inside `FailCalibration`; `quality.Instrument` in
`RaiseIssue.about_id`; package `co.acme.quality-routes@1.1.0`; U4a F15 (`unnamed file`); reference page.

Size: 517 hand-written production lines added (schema YAML in, package YAML and generated files out);
about 290 after sections 1 to 3, so 4 and 5 were built here.

## Gates (at d5bc25523 unless said)
| Run | Result |
|---|---|
| `just check` | exit 0; compat additive, baseline stale |
| gate quality + confidentiality | 1417 passed, 4 xfailed |
| `just gate-pg` quality | 1030 passed |
| gate tests/kit | 357 passed |
| gate schemareg + tl-schema | 1341 passed |
| gate dev/tests | 474 passed |
| `just pins` | exit 0 (19 entries) |
| `P2-INSP.sh`, `P2-QUAL.sh` | both OK on sqlite and postgres; no file changed |
| gate of 25 single files (api, cli, mcp, tui, web, services) | 709 passed, 1 failed (`insp impact` unclassed) |
| after that fix, `test_start_subject_check.py` | 80 passed |

Not run: the full suites (GitHub).

## Mutants (on `test_calibration_block.py`)
Sentinel (standing always good) killed, 16 failed. 5 of 5 killed: `>=` on `due_on` (3), UTC day for site day (1),
class filter left out of the count (1), hard mode skipped (5), no issue when a route is in force (4).

## Not refreshed
Event schema baseline: optional fields on `Inspection.ResultRecorded` and `Instrument.CalibrationFailed`.
No TUI snapshot, permission snapshot or OpenAPI baseline changes.

## Owner gates (PENDING)
Setting `block_mode`; event fields; route `GET .../impact`; publish of `co.acme.quality-routes@1.1.0`.

## Open
An agent that may read an inspection now sees the keys, names and warnings of its instruments
(`get_inspection`, API and MCP), though the instrument register is closed to agents. The spec asks for the API
detail; nothing says whether agents are meant.

Known limit: the forms runner and screens send no instruments.

## Round 1 fixes
Deviations: `calibration.impact` returns a fifth value, `failures`. `tl insp impact` refuses an agent with the kit's
text ("this register is not open to agents"); the route keeps its own ("not open to agents").
F1 the verb refuses an agent. F2 `insp_views.for_caller` on the API, MCP and `tl insp show`; answers the first item
under Open. F3 `failed_on` / `--failed-on`, `failures`. F4 heading `Readings since calibration`. F5 page row test.
The "Earlier failures" line lists all days but the newest, whichever day is asked for.
Open: as ruled, no row means no section, so a newest window with no reading hides the record page's section even
when an earlier failure has rows; the route and the verb still name those days.
Gates: `just check` 0; quality 580 passed (sqlite); `gate-pg` quality 1048 passed, 2 failed (the new CLI tests needed
a session there), then the calibration file 84 passed; API, CLI, TUI and twin walk files 233 passed, 4 xfailed; MCP
files 39 passed. A later type fix in one test helper: that file 49 passed (sqlite). Demos and `just pins` not rerun.
Mutants: agent check left out, 3 killed it; `failed_on` ignored, 2; sentinel (always good), 16.
Would move: the OpenAPI baseline (additive: `failed_on`, `failures`). `openapi.json` is regenerated, baseline is not.
