# P2-QUAL U4a: the instrument register and its calibration history

## Rounds 2 and 3 (security review F1 to F14; rulings in the spec)
Deviations:
- F10: only the payload `at` of a failure is the site midnight. `effective_at` is the recording time for every kit event
  (`kit/engine.py` `_events` sets none); changing it is a kit change. Accepted; DEFERRED row.
- F9: the declared `hidden: open` reason is worded shorter than ruled (generated line limit). Accepted.
- F5: the command line fills `expected_version` itself (kit), so the refusal is met on the API only. DEFERRED row.
- Round 3 ran `just check` and its gates one after another in one background job, not one gate per job.

F1 to F10 are in `1b585911b` (format `dc6ffaff5`); F11 to F14 in `39a1b8007`. F11 replaces the time window of F2: a
file is eligible unless a calibration entry in force holds it. F13: `plain()` covers U+202E (category Cf).
`_ASCII_LOWER` is private in `tl_core.kit.reads`: defined again. About 150 added production lines over round 1.

| Run at `39a1b8007` | Result |
|---|---|
| `just check` | exit 0; compat additive, baseline stale (not run) |
| gate quality | 531 passed |
| `just gate-pg` quality | 966 passed |
| gate tests/kit | 357 passed |
| `just pins` | exit 0, 252 passed |
| at `dc6ffaff5` (round 2) | quality + confidentiality 1375 passed, 4 xfailed; tl-schema + tl-api 3817; P2-QUAL.sh exit 0 |

Not run: tl-core, tl-cli, tl-tui, tl-web, tl-mcp, services (the full suite runs on GitHub).
Round 2 fixes fail without them: the new tests on the round 1 code, 19 failed (F2 to F9); F1 fails on Postgres with
`LOWER(:serial)` put back; F10 with the failure's `at` set to now; F7 with the raw name. Round 3 tests on the round 2
code: 5 failed (F11 to F14).
Mutants: round 2 sentinel (no `due_on`) and 4/4 killed (failure closes the window, version not required, rejected file
kept, instrument's interval in a correction). Round 3 sentinel and 1/1 killed (eligible ignores `replaced`).

## Round 1 deviations
1. **Stop line, size.** 832 added lines of hand-written production code and schema YAML (766 without blank and comment
   lines; `handlers/instrument.py` 249, the three schema YAML files about 430). The spec says about 490, stop past 600.
   It was measured after the build. Nothing was trimmed to fit. The orchestrator decides.
2. **Stop line, TUI snapshot.** `test_snapshots_links.py::test_command_palette` fails: the palette gains the entry
   "Instruments". Not refreshed. With that register filtered out of the run, the snapshot passes.
3. **The `quality` command line verbs are renamed.** The kit suffixes the reads once a module has two registers:
   `list|open|show|export` are now `list-issues|open-issues|show-issues|export-issues`, and `edit` is `edit-issue`.
   `dev/demos/p2_qual_demo.py` and the tests follow. Keeping the old names needs a change of the kit (not allowed here).
4. `Instrument.Registered`, `Edited` and `Retired` have an optional `at` (valid time): the schema test requires a
   tagged slot of every new event class, and the baseline is not to grow.
5. An existing ledger needs `tl --db <db> init` before `tl --db <db> projections rebuild --only quality_issue`: the
   rebuild alone fails with `no such table: cur_quality_calibration`. Run on a ledger without the tables: exit 0,
   `replayed 0 events`, `subject check: 0 records differ`.
6. `corrects_last` is refused by one check (the newest entry is a calibration); a Failed instrument's newest entry is its
   failure, so the separate state check would never fire and is not written.
7. An agent's API register read answers 403 "not open to agents" (the kit's answer, as for issues); MCP answers
   "unknown register".
8. Older tests that listed registers, actions, palette entries or ran the issue's kit case as the only one were updated
   to name the instrument. `issue_shown.py`: `_quoted`, `_name` are now `quoted`, `name_of`.

## Built
`quality.Instrument` (`kit.yaml`, `instrument.yaml`, workflow, `INST` numbering, three words), five commands, hooks and
projection in `handlers/instrument.py`, offers that show and carry the certificate, `INSTRUMENT_CASE`,
`tests/test_instruments.py`.

## Would change, not refreshed
Event schema baseline: five `Instrument.*` v1 (`just compat-update`). TUI snapshot
`tests/__snapshots__/test_snapshots_links/test_command_palette.raw` (one entry). The permission snapshot is in.
Candidate learning: a second register in a module renames that module's read verbs.
