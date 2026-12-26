# P2-HSQL-T: the table of subjects

## Deviations
1. `packages/tl-mcp/tests/test_dev_rebuild.py`: two expected lists gain `core_subject` (any selection now includes it).
2. `tl-mcp` imports `selected_projectors` from `tl_adapters._unit` (`db.py` is outside Allowed paths).
3. The check leaves out records of a module that is not installed: they have no row on purpose.
4. An intake item has no command (no intake service yet): the test stages its two events with the intake world.
5. The gate ran all of `packages/tl-core/tests`, not only its projection tests.
6. The full demo test on Postgres generates the project there: about 16 minutes in one test (mark 2400 s).
   A cheaper form (copy the SQLite demo's events, rebuild) would not check live writes of the demo on Postgres.

## Built
- `cur_core_subject` (class `RecordSubject`), `projection/subject.py` (`RecordSubjectProjector(specs)`, `_links(specs)`,
  `subject_drift`), registered after the module projectors and before the outbox. Nothing reads the table.
- `_unit.selected_projectors`: both `rebuild_projections` use it; a selection also rebuilds `core_subject`.
- `tl projections rebuild` and `tl ledger verify` run the check (count, 20 lines at most, exit 1).
- Runbook `docs/runbooks/record-subjects.md`.

## Tests
`tests/projections/` (one world per module group covers all 22 declaring types; rebuild kinds; F1; late type; gained
link; raising projector; planted drift; full demo), `tl-adapters/tests/test_selected_projectors.py`,
`tl-cli/tests/test_cli_subject_check.py`. No existing test was removed.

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
