# P2-REGISTER-S6b: the register import (second half of S6)

Status: waits for S6a merged (r4, 2026-12-23)
kind: piece
tier: builder
review: full
Labels: core, confidentiality
Branch: `p2/register-s6b-import`; worktree `/home/user/wt/register-s6b`. No schema change. Dependency allowed: the workspace package `tl-extract` for `tl-mod-techreg` (and `tl-cli` if the CLI needs `tl_cli.session`).

## Goal
`tl techreg import` plans a CSV or XLSX file against the items the person can read, and applies it in one unit of work.

## Context (at most 10)
S6a report; design 3.1, 3.3, 3.4; `packages/tl-cli/src/tl_cli/tag_import.py`; `packages/tl-modules/engineering/src/tl_mod_engineering/imports/mapping.py`;
`packages/tl-extract/src/tl_extract/{tabular,table,reading}.py`; `packages/tl-modules/techreg/src/tl_mod_techreg/{rules.py,handlers/}`; `packages/tl-core/src/tl_core/numbering/config.py`.

## Allowed paths
`schema/modules/techreg/kit.yaml`; `packages/tl-modules/techreg/**`; `uv.lock`; `tests/confidentiality/test_techreg_rows.py`; generated output; consequential pins; the report.

## Parts
- `imports/mapping.py`: a YAML template file (`--map PATH`; no pack section in this slice): `name`, `item_type` or a column with `to: type`, `columns: [{column, to, type}]` with `to` one of `type key local_no parent revision credit_qty scope_item psets.<pset>.<property>`, `ignore`. Unknown keys refused.
- `imports/plan.py`: pure `plan_register_import(rows, rules, existing, taken_keys, scope_items) -> Plan` with `new`, `changed`, `unchanged`, `removed`, `invalid`. `existing` = items the viewer can read; `taken_keys` = every record key of the project; `removed` = readable Active items of the file's types not in the file (listed, never touched). Composed key `{parent}-{local_no}` when the file gives no key. Parents may come from the same file (order them).
- Fixed row texts: `<column>: <reason>` for blank or unreadable cells (never the cell's text), `key repeated in file` (both rows), `parent not found` (absent or hidden), `parent type not allowed`, `parent cannot change`, `key not available` (held by a hidden, void, superseded, other-type or other record), `scope item not found` (new rows only).
- `rules.py`: `NumberingRule.pattern` passed through. A key that does not fit the named numbering pattern is `new` with `key_status violation` and `pattern_code`; otherwise `ok`. Never `""` (D21).
- Command `ApplyRegisterImport` (`custom: Item`, no target, word `techreg.import`, inputs `pack`, `mapping` (json), `rows` (json), `plan_digest`, `skip_invalid`, `run`): re-plans under the applier; a digest that differs: `the register changed since the plan was made; run the plan again`; invalid rows without `skip_invalid`: `the file has invalid rows; fix them or skip them`. New rows use S6a's create function (`origin` `import`), changed rows its revise function (seam included), all `source` `import:<run>`, one correlation id, all or nothing.
- Class (D21): never read from the file; `classes.normal(child_class(parent))`, read inside the applying unit, so a row under a restricted parent is restricted, also when the parent was raised after the plan.
- `cli.py` `techreg_app` (`cli_groups`; the kit verbs join it): `tl techreg import FILE --pack NAME@VER --map PATH --project P [--sheet S] [--apply] [--skip-invalid] [--actor A]`. Planning needs `techreg.import` too. Output: `new=N  changed=N  unchanged=N  removed=N  invalid=N`, `new by type: <type> N, ...`, then `+ key`, `~ key  field: old -> new`, `- key`, `! line N: text`; without `--apply`: `dry run: nothing written; add --apply to write`. The kit verb `apply-register-import` stays (json inputs, no form).

## Size and budget
File at most 5 MiB: `the file is larger than 5 MiB`. At most 5,000 data rows: `the file has more than 5000 data rows; split the file`. Checked before parsing cells; the command checks the row count again. No formula evaluated, no path read from a cell.
Plan of 2,000 rows: a fixed number of read statements (no query per row, the viewer filter in bulk; bulk id lists in chunks of 200, as S6a's lookup). Report seconds for plan and apply of 2,000 new welds on SQLite; apply over 120 s: `blk`.

## Tests
`test_import_plan.py` (pure, each class and text), `test_import_apply.py` (both databases): 1 line, 4 isos, 6 spools, 48 welds plus 2 invalid rows; a second file gives `changed 3, new 2, removed 1`; envelope `updated_at` compared on changed and on unchanged items (D21); all or nothing on a failing row; stale digest; limits; a cell starting `=` stays text; rows under a restricted parent are restricted.
Walk rows: with a restricted iso, an uncleared importer gets `key not available` for its keys and `parent not found` for its children rows, and it is in no count and not in `removed`; texts equal those for never-made ids.

## Hidden-SQL cost
0 bytes (existing items are read with the existing item source). Headroom stays 1,403. The longest plan statement goes in the report.

## Mutation (sentinel + <= 5, 3 lines)
The viewer filter on `existing`; the digest check; `taken_keys` limited to readable; the row cap; the class from the parent.

## Gate
`uv sync --all-packages`, `just gen`, `just check`, `just pins`; `just gate packages/tl-modules/techreg/tests tests/kit tests/confidentiality/test_techreg_rows.py` and the client files that pin verbs or groups; `just gate-pg packages/tl-modules/techreg/tests tests/confidentiality/test_techreg_rows.py`.

## Report
`docs/reports/P2-REGISTER/S6b.md`, <= 60 lines: deviations first; the map format (T02b writes the files); the timings.

## Escalation
A change in `tl_core` or the grammar; a count or text that differs for a hidden item: `blk`.

## Blocked
(builder writes here)

## Decision
(supervisor writes here)

## Added from the S6a review (2026-12-23)
- `ReviseRegisterItem`: a changed `local_no` on an item whose key was composed or allocated is refused with the text create uses for
  that mismatch (Q16 default). `+t` both key kinds, and a free key where the change is allowed. Import rows follow the same rule.
- `SupersedeItem` without `parent_id` when the old parent is no longer Active answers `parent not found` though the person named
  none: say in the command's help that `parent_id` is then needed. No new refusal text.
