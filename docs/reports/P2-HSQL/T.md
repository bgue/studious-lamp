# P2-HSQL-T: the table of subjects

## Deviations
1. Tests are in `tests/property/`, not a new folder: a new test directory has no place in the hosted shard table.
2. The demo project is generated on SQLite only; on Postgres its events are restored and replayed. One live
   generation on Postgres was run by hand and passed (965 s for the test; too slow for a hosted job). Live writes of
   each command are tested on both databases.
3. `tl-mcp/tests/test_dev_rebuild.py`: two expected lists gain `core_subject`.
4. `tl-mcp` imports `selected_projectors` from `tl_adapters._unit` (`db.py` is outside Allowed paths).
5. The check prints on stderr (an archive test pins `ledger verify`'s one stdout line), skips a ledger with no
   projection tables (events only), and leaves out records of a module that is not installed (no row on purpose).
6. An intake item has no command (no intake service yet): the test stages its two events with the intake world.
7. The first gate ran all of `packages/tl-core/tests`, not only its projection tests.

## Built
- `cur_core_subject` (class `RecordSubject`), `projection/subject.py` (`RecordSubjectProjector(specs)`, `_links(specs)`,
  `subject_drift`), registered after the module projectors and before the outbox. Nothing reads the table.
- `_unit.selected_projectors`: both `rebuild_projections` use it; a selection also rebuilds `core_subject`.
- `tl projections rebuild` and `tl ledger verify` run the check (count, 20 lines at most, exit 1).
- Runbook `docs/runbooks/record-subjects.md`.

## Tests
`tests/property/test_record_subject.py` (one world per module group covers all 22 declaring types; rebuild kinds;
absent module; late type; gained link; raising projector; planted drift), `test_record_subject_demo.py`,
`tl-adapters/tests/test_selected_projectors.py`, `tl-cli/tests/test_cli_subject_check.py`. No test was removed.

## Mutants (SQLite run of the case tests and the selection tests)
Sentinel (the copy stores nothing) killed. 6/6 killed: NULL row for an absent module's type; only the stream's record
copied; late rule dropped; partial-rebuild rule dropped; check ignores a missing row; projector before the modules.
The late rule changes nothing after a live command (the traveler's own event follows in the same append); it is
killed by a test that writes the envelope alone.

## Cost (demo ledger, 18,837 events, 5,065 reach the projector; two runs each)
| | SQLite | Postgres |
|---|---|---|
| projector time per writing event | 0.17 ms (2.1 statements) | 0.98 ms |
| full rebuild without / with | 10.8-14.4 s / 12.2-14.3 s | 92-95 s / 102-104 s |
| `tl projections rebuild` with its check | 17 s | not measured |

A cheap change: one `INSERT ... SELECT ... ON CONFLICT` for each table would save the 694 column reads (about 7% of
the statements). Most statements are the type read of each event and the row of each new record.

## Candidate learning
A full demo project on Postgres takes about 14 to 16 minutes to generate; `pytest-timeout` is 300 s by default.

## Gates
- `just check` exit 0. `just pins` PASS, 248 passed; headroom 806 (WARN, not touched here).
- `gate-pg` of adapters, tl-core tests, subject tests, cli, mcp dev, lake, schema, property, archive (before the last
  fixes): `part 1: exit 1, 2 failed, 7791 passed, 15 skipped in 6530.79s (1:48:50)`: the known
  `test_the_alias_saving_keeps_headroom[user:treyes]` and the archive verify test, fixed since.
- After the fixes, `gate-pg tests/archive` + three CLI files: `part 1: exit 0, 217 passed in 163.60s (0:02:43)`;
  `gate-pg tests/property tests/archive`: `part 1: exit 0, 195 passed in 587.74s (0:09:47)`.
- `gate tests/kit`: `part 1: exit 0, 319 passed in 201.42s (0:03:21)`.
- `gate dev/tests`: `part 1: exit 0, 472 passed in 305.15s (0:05:05)`.

## Fix round 1
- F1: the check LEFT JOINs the module table; a missing module row of an installed declaring type is drift
  (`no row in <table>: full rebuild needed`). Ticket item 4 amended (coordinator's decision), runbook corrected.
- F2: a quarantined registration no longer counts, in one fragment used by the projector and the check.
- F3, F4: verify skips only with both tables absent (and says so), exits 1 with `cur_core_record` alone absent, and
  prints how many records of absent modules were left out.
- Mutants 2/2 killed (LEFT JOIN back to JOIN; status condition dropped).
- Gates: `gate-pg` subject, archive, cli, mcp files 233 passed; schema and settings 1306 passed; dev/tests 472 passed;
  `just check` exit 0.
