# T03 the register report (`tl report technical-register`)   kind: piece   review: full   base: p2/register
Branch `p2/register-t03-report`, worktree `/home/user/wt/register-t03`. Runs beside T05 and QUAL U0b.
Tier: it reads and filters module records and checks an access word, so builder.

## Shrunk: the full list is dropped
The README row's lists and export are the kit's: `tl techreg list|show|export` (`tl_cli/kit_group.py` `_reads`), and `export` reads every page under `techreg.export`, command line only (`add_export`; `export: cli`). DF9's "full list" is done. Do not add a command.
The export does not cover the report of clause 8: it has no traveler steps. That row is all T03 builds.

## Build
`tl_mod_techreg/report_rows.py`: the stub and `reports=` in `module.py` are committed (empty tuple). Add one `Report`:
name `technical-register`, title `Technical register`. Precedent for the word check: `tl_mod_permits/report_rows.py` `_check_view`.
Columns, in order: `key, item_type, parent, revision, state, credit_qty, credit_unit, steps_confirmed, steps_total, confirmed, reconfig_due`.
- Order of work in `rows(conn, scope, viewer)`: refuse an agent holder (`holder_for_actor(conn, viewer.actor).kind`), then `require_word` `techreg.export` (`names.EXPORT`), before any read.
- Items: `tl_core.kit.reads.list_register` of `KIT.record("Item")` in pages of 500, `today=due_day(conn, scope)`, `viewer=viewer`. Its `parent_key` is already empty for a hidden parent.
- Steps: `tl_mod_route.subject_reads.live_step_states(conn, ids)` once per page (it filters by the current viewer; `report_out.render` sets it). `steps_total` = `len(planned)`, `steps_confirmed` = states `confirmed`,
  `confirmed` = their step names joined by `; ` (the key when the route does not resolve). No traveler: the three empty. `complete` false: the three read `unread`.
- All item types, one report: `tl report` has no `--type` and none is added (Q29). Size of a weld is its credit quantity (inch-dia). No NDE column (Q24).
- No column name ends `_id` (`test_reports_v3.py:173`). Formula cells are quoted by `report_out.csv_cell`: test it, do not repeat it.

## Tests
`techreg/tests/test_report.py`: header and one row per visible item; steps of a weld before and after a confirm; excluded step (`when` false) not in the total; superseded and void rows carry their state; a key or name starting `=` is quoted;
501 items: all rows once (`s4b_world.copy_weld`); 2,000 welds with travelers under 1 s on SQLite (print the figure; over is a stop, not a loosened number).
`tests/confidentiality/test_techreg_report.py`, readers as `test_techreg_rows.py:70-77`: `dora` and `ada` (with the export word) see all; a holder of the word without clearance gets the rows of a world without the restricted iso, byte for byte, no gap or count;
restricted parent of an open child leaves `parent` empty. Refused with the word text, before the header line: `vera` (no word), `user:dev` on a dev ledger, `agent:bot` with a controller grant.

## Allowed paths
`packages/tl-modules/techreg/src/tl_mod_techreg/report_rows.py`, `packages/tl-modules/techreg/tests/test_report.py`, `tests/confidentiality/test_techreg_report.py`, `docs/reports/P2-REGISTER/T03.md`.
Not `module.py`, `views.py`, `sections.py` (T05), `tl_cli/`, `tl_core/`, route. A list of report names pinned elsewhere that grows is a consequential pin: list it.

## Gates
`just check`; `just gate packages/tl-modules/techreg/tests/test_report.py packages/tl-modules/techreg/tests/test_spec_and_words.py tests/confidentiality/test_techreg_report.py tests/confidentiality/test_reports_v3.py tests/confidentiality/test_techreg_labels.py packages/tl-core/tests/test_report_hook.py`;
`just gate-pg packages/tl-modules/techreg/tests/test_report.py tests/confidentiality/test_techreg_report.py`; `just pins`.

## Mutants (sentinel plus 5)
Word check removed; agent refusal removed; `viewer` not passed to `list_register`; second page dropped; excluded steps counted in the total.
## Report
`docs/reports/P2-REGISTER/T03.md`, <= 50 lines.
