# Runbook — certified schedules: certify, read, export, and recover after a restore

Purpose: certify a published schedule snapshot as a baseline, update or recovery, read the certified schedules (current, past, or in force on a day), export every row, and recover the table reads after a restore. Reference: [`docs/reference/certified-schedules.md`](../reference/certified-schedules.md). Decision: ADR-0015.

## When to use
- A document controller certifies a snapshot that is the schedule of record for a kind (baseline, update or recovery).
- A downstream report reads the certified schedules and a row, a status or a page looks wrong.
- After a restore from the archive or a backup: `activities` and `relationships` answer 409 `typed_rows_missing` until the typed rows are written again.

## Before you start
- Access: certifying needs the word `schedule.certify` (the document controller, or an admin). Reading needs `schedule.view` on the project. An agent token reads on the same terms as a person (it needs `schedule.view` on the project; owner decision Q9, 2026-12-11) but cannot certify: no agent holds `schedule.certify`, the command is not one an agent runs directly, and no agent tool proposes it.
- The snapshot must be Published (or Superseded). A Valid snapshot is refused with `publish it first`. Publish it with `tl xer publish` (see `docs/runbooks/schedule-snapshots.md`).
- Safe to run during business hours: yes. Certifying writes one record and one event and changes no snapshot. Reads write nothing.
- Dev defaults: `TL_DB` as in `docs/runbooks/postgres-local-setup.md`. `--actor` defaults to the signed-in user.

## Steps

### 1. Certify a snapshot (controller)
The number is the **snapshot** number within the schedule (`3` for `MAIN#3`), not the certification number.
```
uv run tl certified certify 3 --project P123 --schedule MAIN --kind update --note "Week 49 update"
```
Expected: `certified MAIN#C3 update`. The certification is `MAIN#C3`, the kind is `update`.

Refusals, with their fixed texts:
- a plain user: the same gate text as `tl xer publish`, naming `CertifyScheduleSnapshot`;
- a snapshot that is not Published or Superseded: `publish it first` (Valid) or `only a Published or Superseded snapshot can be certified`;
- a kind not in the list: `kind must be one of: <the words>`;
- the same snapshot again for a kind it is already the current certification of: `already the current <kind> certification`.

### 2. Change the kinds list (setting `schedule.certification_kinds`)
Words are lower case, start with a letter, and are at most 32 characters. At most 12 words count; a longer list is refused at certify time. The setting can be set at platform, company or project level.
```
uv run tl config set schedule.certification_kinds baseline,update,recovery,handover --project P123
```
Expected: `set`, with the key, the layer and the value. Removing a word does not change certifications already made: they keep the word they were made with.

### 3. Read current and past
```
uv run tl certified ls --project P123 --schedule MAIN
uv run tl certified ls --project P123 --schedule MAIN --status all
uv run tl certified show MAIN 3 --project P123
```
Expected: `ls` prints one line per certification and `none` when nothing matches. The line layout below is illustrative; no report captures the exact text: `MAIN#C3  update  current  snapshot 3 ...`. `show` prints one `name: value` line per field, both hashes and both table paths. A past certification shows `superseded_by_number`.

### 4. Read as of a day
```
uv run tl certified ls --project P123 --as-of 2026-11-30
```
Expected: for each schedule and kind, the certification in force on that day (made on or before it, UTC). A day before the first certification prints `none`, not an error.

### 5. Export every row
```
uv run tl certified activities MAIN 3 --project P123 --format csv --all --out main-c3-activities.csv
uv run tl certified relationships MAIN 3 --project P123 --format csv --all --out main-c3-relationships.csv
```
Expected: `wrote main-c3-activities.csv  rows <n>`. `--all` walks every page from the first and writes one header line. `--all` cannot be combined with `--offset`. An existing file is kept unless you give `--force`. `--all --out` exists for `activities` and `relationships` only.

For a page on the screen, use `--limit` (1 to 5000) and `--offset`. A partial page ends with `rows a-b of n, next --offset k`.

### 6. Recover after a restore
Symptom: `tl certified activities` or `relationships` (or the same routes) answer 409 `typed_rows_missing`, with the text `the activities of MAIN#3 are not in the database (after a restore?): an admin runs tl xer reconcile`. The header and the lists still answer.

1. Restore the database from the archive (`docs/runbooks/restore-from-archive.md`).
2. Write the typed rows again from the source files (admin):
   ```
   uv run tl xer reconcile
   ```
   Expected: `requeued <n>` and one line per built snapshot. Exit code 1 means a file no longer gives the rows the ledger recorded: see `docs/runbooks/schedule-snapshots.md` ("After a restore") and `docs/runbooks/object-store-reconciliation.md`.
3. Build what reconcile queued:
   ```
   uv run tl xer worker --once
   ```
4. Read the table again: `uv run tl certified activities MAIN 3 --project P123 --limit 5`. It prints rows, not the 409 text.

### 7. Correct a mistaken certification
A certification is never edited, withdrawn or deleted. To correct one, certify the right snapshot as the same kind. The new certification becomes current, and the mistaken one becomes past with `superseded_by_number` set to the new number. The same snapshot cannot be certified again for a kind it already holds as current.

## Verify
- `uv run tl certified ls --project P123 --schedule MAIN --status all` lists the new certification as `current` and the older one of the kind as `past`.
- `uv run tl certified show MAIN <number> --project P123` shows the `source_sha256` and `typed_sha256` of the snapshot the certification names.
- After a reconcile, the table reads return rows, and `tl xer reconcile` again prints only `ok` outcomes.

## Roll back
- There is no roll back for a certification: it stays in the record. Supersede it by certifying the right snapshot (step 7).
- To change the kinds list back, run step 2 with the previous words. Existing certifications keep their words.

## Not run
The commands above were not run in this ticket: they need a populated ledger with published snapshots. They are covered by the demo `just demo P2-SCH2` (clauses 1 to 8, run in T08) and by the CLI tests of T06 and T06b. Only `uv run tl certified --help` and `uv run tl config set --help` were run here, to check the group name and the argument order.

## Related
- `docs/reference/certified-schedules.md` (routes, fields, paging, errors)
- `docs/runbooks/schedule-snapshots.md` (upload, build, publish, reconcile)
- `docs/modules/schedule/README.md`, ADR-0015
