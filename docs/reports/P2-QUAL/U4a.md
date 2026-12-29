# P2-QUAL U4a: the instrument register and its calibration history

## Deviations first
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

## Checks (both databases where named)
| Run | Result |
|---|---|
| `just check` | exit 0; compat: additive, "baseline stale: `just compat-update`" (not run) |
| gate quality + confidentiality + services | 2 failed, 2118 passed; both expected-action lists, fixed, rerun green |
| gate tests/kit | first 3 failed (issue case now partial), after the fix 357 passed |
| gate tl-schema + tl-core + tl-cli | 2 failed, 7830 passed, 10 skipped; offline table and valid-time tag, fixed, rerun green |
| gate tl-api | 2 failed, 2715 passed; register slug lists, fixed, rerun green |
| gate tl-tui + tl-web | 5 failed, 4313 passed; 4 lists fixed and rerun green; 1 is the palette snapshot |
| gate tl-mcp | 788 passed, 1 skipped |
| `just gate-pg` quality | 1 failed, 938 passed; a test of this piece (CLI on Postgres), fixed; its file 46 passed |
| `just pins` | 1 failed, 251 passed: the permissions snapshot (owner gate) |
| `dev/demos/P2-QUAL.sh` | exit 0 |

The three large gates were not rerun in full after their fixes. The first gate script reached the two hour background
limit during the tl-api gate; that gate and the rest were run again as separate tasks.

## Mutants (`test_instruments.py`)
Sentinel (no `due_on` written) killed. 5/5: retired serials still counted; given certificate not compared; due upper bound
dropped; correction allowed in Failed; rebuild leaves `cur_quality_calibration`.

## Would change, not refreshed
- `dev/permissions.snapshot.json`: `RegisterInstrument`, `EditInstrument` (user), `RecordCalibration`, `FailCalibration`,
  `RetireInstrument` (controller), all `excluded:reserved`.
- Event schema baseline: five `Instrument.*` v1 (`just compat-update`).
- TUI snapshot `tests/__snapshots__/test_snapshots_links/test_command_palette.raw` (one entry).

## Open
- A failure date is not held against earlier entries (the spec orders calibrations only). Should it be?
- Candidate learning: a second register in a module renames that module's read verbs.
