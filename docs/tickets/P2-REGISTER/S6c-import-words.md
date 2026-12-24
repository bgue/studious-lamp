# S6c the import turns a list's words into the pack's codes, and warns of values that do not conform   kind: piece   review: full   base: p2/register after T02b

Seen (T02b): the platform stores a value outside a closed list and marks it (`services/psets.BLOCKING_KEYWORDS`), as D22 says. So `WELD TYPE` = `LAP` plans as a plain new row, and the person
who applies 2,000 rows learns nothing. The map cannot translate a word (`BUTT` to `BW`) either, though the tag and document maps can (`values`, `dev/seed/templates/tag-list-instrument-index.yaml`).

1. **`values`** on a property column of the map (`{column: "WELD TYPE", to: psets.weld.weld_type, values: {BUTT: BW, SOCKET: SW}}`): the cell is looked up before `type`; a word not in the table is
   taken as written (so codes still pass), and is warned of under 2 when the pack does not have it. At most 200 entries, texts by the rule of cells; only on `psets.*` columns; part of the plan's digest.
2. **Warnings** in the plan: a new or changed row whose values do not conform (the issues `validate_psets` gives beyond the blocking ones: value list, range, pattern) keeps its place in new or changed
   and is also listed: `? <row word> N: <column>: <value> is not in the list` / `is out of range`. A missing required value is not warned of (D31, S4). At most 1,000 listed, then `and n more`.
   The CLI prints them after the changes and before the invalid rows, and `applied ...` gains `nonconforming=n`. Apply is not stopped, no option is added.
3. A value that did not conform before and is not changed by the row is not warned of. No text about an item the viewer may not read.
4. The weld map of T02b gets a `values` table and rev D one `LAP` row (counts in its test follow); its comment that says a word is not refused is made true again.

No new command, event or word. `ApplyRegisterImport.mapping` grows by an optional key: additive; the orchestrator refreshes the API description if it moves. Plan: still 4 statements.
Tests beside `test_import_plan.py`, `test_import_apply.py`, `test_sample_lists.py`. Gate: `just check`; `just gate` techreg tests; `just gate-pg` the import tests. Mutants: sentinel plus 4.
Allowed: `packages/tl-modules/techreg/**` (not `schema/`), the T02b files, the report. Report `docs/reports/P2-REGISTER/S6c.md`, <= 50 lines.
