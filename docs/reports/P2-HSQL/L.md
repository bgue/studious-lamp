# P2-HSQL L: a record that is readable again returns to the lake

Commit `19cd6221f` on `p2/register-hsqll` (base `p2/register` @65a99b9b5). Not pushed.

## Deviations
1. A file `subjects.count` in the lake directory holds the ledger's number of `cur_core_subject` rows. It is a total that
   includes hidden records, never an id, and is in no lake table (`lake_query` cannot read it). See Question 1.
2. `ingest.delete_keys` binds the keys as a JSON parameter. Before, it wrote them to a scratch file in the lake directory,
   hidden ids included, which a crash could leave there. What the purge removes is unchanged.
3. Redacted bronze events are copied again when they are readable now. Before, they stayed redacted until a rebuild.
4. `test_marts_confidential.py`: one `monkeypatch.setattr` line on the removed import `tl_lake.sync.confidential_sources`
   is gone. No test or assertion removed. `_family_types` is removed (nothing else used it).

## What changed
- `_visible_again`: every record the lowest reader may read that the lake's `cur_core_record` lacks, any type.
- A sync at an unchanged head asks that only when the stored-subject count differs from `subjects.count`; it then makes a
  snapshot only if something is missing. Such a run has `first_seq = last_seq + 1`, and `tl lake sync` prints an empty
  range with 0 events (the CLI is outside the allowed paths).
- Entry point of `tl lake sync`, the purge's selection, models viewer files: not touched. No schema change.

## Tables the purge empties, each compared with a lake built from nothing (`tests/test_lake_returns.py`)
`cur_core_record`, `links` (both ends), `pset_values`, `cur_documents_document`, `cur_documents_revision`,
`cur_materials_movement`, `cur_materials_stock`. Also bronze `events` and the marts `mart_document_status`,
`mart_document_turnaround`, `mart_document_issues`, `mart_materials`, `mart_iwp_readiness_history`; each non-empty.
The lake has no table of files. Schedule tables and `xer_*` are not purged by record.
Cases: subjects emptied then rebuilt (lake synced before, and never); documents module absent then present; a crash in
the purge, in the gold marts and before the count file is written. Hidden ids are searched in every lake table, every
text the process writes and, for a lake never synced, every byte and Parquet row of the lake directory.

## Speed (SQLite, median ms, `sync_lake` only; before = base `tl-lake` source)
| Ledger | Nothing new: before / after | One new event, nothing to bring back: before / after |
|---|---|---|
| demo P200 (18,837 events), two runs | 157, 178 / 169, 155 | 600, 790 / 643, 615 |
| 100,000 records | 183 / 137 | 877 / 924 |
Under the 1.5 limit (run-to-run noise is about as large as the differences). Postgres speed not measured.
The first sync after a rebuild at an unchanged head reads the whole ledger (about 0.9 s at 100,000 records), once.
The review's `c_lake.py` on the demo ledger now ends with "missing for good {}".

## Gates
- `just check`: pass (first run failed on `ruff format` of `sync.py`; reformatted and rerun).
- `just gate-pg packages/tl-lake tests/confidentiality/{test_forms_draft_history,test_twin_walk}.py`:
  469 passed, 8 xfailed, 0 failed, 1731 s, both databases.

## Mutants (`test_lake_returns.py`, SQLite)
Sentinel (nothing is brought back): killed. No trigger at an unchanged head: killed. No event restore: killed. Hidden
records counted as missing: killed. Keys written to a file: killed. Count written early: the first form (early only when
the head had moved) survived and is equivalent, since that path asks anyway; a corrected form (written before the
question and the commit at an unchanged head), a sixth run, was killed.

## Limits
- A visibility change that keeps the stored-subject count waits for the next event.
- An event copied with one reference removed keeps it removed until `tl lake rebuild` (only fully redacted rows return).
- Older lake snapshots still hold rows of records hidden later (`AT (VERSION => n)`); this piece did not change that.

## Question
1. Is a ledger-wide count in `subjects.count` acceptable? Without it, either a rebuild with no later event leaves the lake
   short until the next event, or every idle sync reads the whole ledger (about 1.1 s against 0.16 s at 100,000).
