# P2-KIT-S4 — register reads, pickers, the registry, typed answers

kind: piece | labels: core, confidentiality, SQL | review: full | wave 1 | branch `p2/kit-s4-reads`

## Goal
`reads.py`, `registry.py` and `answers.py` filled: any declared register can be listed, filtered, paged, shown and exported as
a given viewer, a form can offer and resolve the records an input may name, and typed text becomes command inputs. For scaffold
the answers equal those of `tl_mod_scaffold.views`.

## Context
`tl_core/kit/{reads,registry,answers}.py`, `tl_schema/kit/ir.py`, `tl_mod_scaffold/_kit.py`, `tl_mod_scaffold/views.py` (the
oracle), `tl_core/confidentiality.py` (module text and the docstrings of `not_hidden`, `not_hidden_each`, `hidden_among`,
`visible_rows`), `tl_core/unlisted.py`, `tl_core/modules.py` (`load_modules`, `use_modules`).

## Allowed paths
`packages/tl-core/src/tl_core/kit/{reads,registry,answers}.py`, `tests/kit/test_s4_*.py`, `docs/reports/P2-KIT/S4.md`.

## Rules
1. Every read: `r.scope = :scope`, `r.type = :type`, `r.voided = false`, the viewer condition, then the filters. The total counts
   the same condition. The order ends in the record id. Empty values sort last in both directions.
2. **A reference column is looked up after the page**, for the ids on it, in one query, and is `None` when `hidden_among` names
   the record or it does not exist. No filter or order may name a reference column: refuse it when the register is built.
   Exception to test: scaffold's request and served record are never hidden when the scaffold is visible, so the oracle agrees.
3. A child that is a record passes the viewer condition itself; a child that is not follows its parent.
4. The state of a record is `COALESCE(status, <first state>)`, in columns, filters and terms. For a
   picker the first state of another module's type comes from `tl_core.workflow.provider.get_workflows()`.
5. Limits: 1 to `MAX_LIMIT`; a page and a detail each run a fixed number of statements, whatever the rows (pin the count).
6. `list_register` takes filter text: a `choice` must be in `choices`; a `flag` is `true` or `false`; anything else is a
   `ValueError` with a fixed text that does not repeat it. `today` must be a date.
7. `record_options` and `resolve_record`: live records of the input's types (only those also in `types`) and
   states in the project the viewer may read;
   `query` matches the start of the key or any part of the title, `LIKE` wildcards escaped. A key of a hidden, missing, voided,
   wrong-type or wrong-state record is one `RecordNotFoundError` text.
8. `export_register` guards spreadsheet formulas in CSV as `views.export_rows` does; column names are the header.
9. The registry reads `load_modules()` each call or caches per loaded tuple, so `use_modules` in a test is honoured.
10. `parse_answers` follows `answers.py`'s text; the error names the label, never the value.

## Tests
- `test_s4_same.py`: about 30 scaffolds in all states; each filter alone and combined, paging, the due list, the detail, both
  exports, for the lowest viewer and a cleared one, against `views` (map field names once; `views.EXPORT_COLUMNS` are the first twelve of the kit's sixteen: compare those).
- `test_s4_hidden.py`: a hidden record is absent from rows, total, children, options, resolution, detail and export, and each
  answer equals the one for a record that never existed; a visible record that points at a hidden one shows `None` (use a
  hand-written `RecordIR` over an existing table where that can happen, for example a requisition or a punch item).
- `test_s4_registry.py`: slugs, a duplicate slug across two modules, a module without a kit.
- `test_s4_answers.py`: a table over every `InputKind`, blank, missing required, unknown name, over-long text left to the model.
- Statement-count pins for list and detail. Mutants: drop the viewer condition from the total; look up reference titles without
  `hidden_among`; drop the type condition; ignore `types`; unescaped `%`; order without the id.

## Gate
`just check`; `just gate tests/kit packages/tl-core/tests/test_hidden_sql_size.py`; `just gate-pg tests/kit`.
