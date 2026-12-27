# P2-HSQL L: a record that is readable again returns to the lake

Commits `19cd6221f`, `897cb1eb1` (fix round 1) on `p2/register-hsqll` (base `p2/register` @65a99b9b5). Not pushed.

## Deviations
1. `ingest.delete_keys` binds the keys as a JSON parameter. Before, it wrote them to a scratch file in the lake directory,
   hidden ids included, which a crash could leave there. What the purge removes is unchanged.
2. Redacted bronze events are copied again when they are readable now. Before, they stayed redacted until a rebuild.
3. `test_marts_confidential.py`: one `monkeypatch.setattr` line on the removed import `tl_lake.sync.confidential_sources`
   is gone. No test or assertion removed. `_family_types` is removed (nothing else used it).
4. Bronze `events` copied while readable stay after their record is hidden (ADR-0016, purge unchanged). The review asked
   for "gone after one sync (tables, marts, bronze, ...)": tables, marts and `lake_query` of them are; bronze is not. See Question.

## What holds now
- Every sync with a non-empty ledger asks who is hidden. It brings back every readable record the lake's `cur_core_record`
  lacks and removes every one it holds that is hidden. With neither and no new event it writes nothing.
- No schema change. Entry point of `tl lake sync` (what is called, and when) and the models viewer files: not touched.

## Tables the purge empties, each compared with a lake built from nothing (`tests/test_lake_returns.py`)
`cur_core_record`, `links` (both ends), `pset_values`, `cur_documents_document`, `cur_documents_revision`,
`cur_materials_movement`, `cur_materials_stock`. Also bronze `events` and the marts `mart_document_status`,
`mart_document_turnaround`, `mart_document_issues`, `mart_materials`, `mart_iwp_readiness_history`; each non-empty.
The lake has no table of files. Schedule tables and `xer_*` are not purged by record.

## Fix round 1
| Finding | Done |
|---|---|
| F1, F2 | `subjects.count` is gone; a writer deletes a file an earlier build left. The idle sync asks the ledger |
| F3 | `status.as_of` orders by `snapshot_id` |
| F4 | tests: hidden at an unchanged head; one hidden while one returns; link to a hidden end; `as_of`; idle writes no snapshot and no count file |
| F5 | runbook sentence on partly redacted events; README and docstring rewritten |
| F6 | a writer removes `tmp/*.ndjson` of its lake (not through a linked `tmp`) |
| F7 | a sync with no new event prints "no new events; n records brought back, m removed". Counts are printed: the text goes to the terminal or log of whoever runs the sync (who has the ledger), not to any table, the query audit line or a `lake_query` reader |

## Speed, idle sync at 100,000 records (median ms of 7, `sync_lake` only; before = base source)
| Database | Before | After |
|---|---|---|
| SQLite | 193 (158 to 183 earlier) | 472 (395 in an earlier run) |
| Postgres | 274 | 824 |
About 2 to 3 times; the 1.5 limit is waived for this by the coordinator. The box was loaded (load about 4.5).
The review's `c_lake.py` on the demo ledger ended with "missing for good {}" (run before fix round 1).

## Gates (on `897cb1eb1`)
- `just check`: pass (first run: two pyright errors in the new test; fixed).
- `just gate packages/tl-lake packages/tl-cli/tests/test_cli_lake{,_watch,_xer}.py`: 325 passed, 426 s.
- `just gate-pg packages/tl-lake tests/confidentiality/{test_forms_draft_history,test_twin_walk}.py`:
  475 passed, 8 xfailed, 0 failed, 1774 s.

## Mutants (SQLite)
Round 0: sentinel killed, 4/5 killed; the survivor (count written early) was equivalent, a corrected sixth run was killed.
Round 1, 3/3 killed: no purge check when idle; no bring-back check; `as_of` ordered by `last_seq`.

## Limits
- An event copied with one reference removed keeps it removed until `tl lake rebuild`.
- Older lake snapshots still hold rows of records hidden later (`AT (VERSION => n)`); this piece did not change that.

## Question
1. Should a sync also redact bronze events already copied of a record that is hidden now? It changes ADR-0016's accepted
   behaviour, so it was not done.
