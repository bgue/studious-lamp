# P2-REGISTER-S6b: the register import (status: done; round 2 applied)

Adds `ApplyRegisterImport` (`techreg.import`, excluded:reserved; no new event) and `tl techreg import`.

## Deviations first
1. Round 2: XLSX rows print `! row N`: `tl-extract` gives no sheet row number. N counts the header and
   the data rows kept.
2. Round 2: `RESERVED_KEY_CHARS` is now core's (`services/records.py`), not a second list in `create.py`.
3. Round 2: a new row of a composed type with no parent is invalid (`<col>: blank`): apply refuses it.
4. `test_changes.py`: the revise that changed an allocated weld's `local_no` is refused (Q16); that test
   keeps the number, two new tests pin the refusal and the free cases.
5. Pins outside `techreg`: `proposable_exclusions.toml` (+1), `test_api_proposals`, `test_auth_review`,
   `test_api_document_controller`, `test_commands`, `test_module_hooks_api` (word + 1).
6. `openapi --check` is red (one more command; additive, `--compat` passes). Not refreshed.
7. `tl-cli` and `tl-extract` are dependencies of `tl-mod-techreg`.
8. `tests/kit/test_s1b_suite.py`: its "only the create command" register now names `CreateItem`.

## Round 2, by number
1. Every cell passes `clean_text`'s rule (and no lone surrogate): `<col>: holds a control character`.
2. Invalid rows: `<col>: not a property of the item`, `<col>: wrong type of value` (changed values too,
   by `validate_psets`), `<col>: too long` / `a key may not hold '@'` (by `CreateItem`'s model).
3. More than 1,000 problems: `the file has more problems than can be listed; fix it and run the plan again`.
4. CSV: the record's first line. 5. `6` and `6.0` are no change (revise too). 6. Digest: pack and map.
7. Deferred: apply holds one transaction (2,000 rows: 15 to 21 s on SQLite), another writer is refused
   after 5 s; a job in chunks when a real register is loaded.

## Readings where the spec is silent
- The viewer filter is in the item statement (`not_hidden`), so there is no id list to chunk.
- "Composed or allocated": a new `local_no` must read `{parent}-{local_no}`; with no adopted rules, the old key decides.
- A changed row needs a revision label, from the file or the item, else `<col>: blank`.
- A type whose import rule is `allocated` (none in the pack) refuses new rows. A removed item's parent is not compared.
- The run name is the file's stem; new items carry no `source_ref`. A blank cell changes nothing on an existing item.
- A missing required property set is `<column>: blank`. Nothing to write: `the file changes nothing`.

## Map format (`--map PATH`; T02b writes the files)
```yaml
name: welds
item_type: piping.weld        # or one column with `to: type`
columns:
  - {column: Iso, to: parent}            # the parent's key
  - {column: Weld, to: local_no}
  - {column: Size, to: psets.weld.size_in, type: decimal}
ignore: [Remarks]
```
`to`: `type key local_no parent revision credit_qty scope_item psets.<pset>.<property>`. `type` (property
columns only): `string` (default), `decimal`, `int`, `bool`. Unknown keys refused; `key` or `local_no` mapped.

## Timings (2,000 new welds, SQLite, 4 cores)
Plan 0.25 s; apply 16 to 21 s; replan 0.2 s. A plan is 4 statements, longest 14,426 bytes. Headroom 1,403.

## Open
- `dev/permissions.snapshot.json` needs `"ApplyRegisterImport": {"delegation": "excluded:reserved",
  "module": "techreg", "word": "techreg.import"}`.
- The plan does not run a module's pset guard. None guards a set of `techreg.Item` today (`xref` does not
  apply); a package that bound one could make apply refuse a planned row.

## Gates and mutants (round 2)
- `just check` green up to `openapi --check` (deviation 6); `--compat`, licences pass.
- `just gate` techreg tests 288 passed; register rows + CLI group file 39 passed; `gate-pg` techreg tests 473.
- Mutants killed: sentinel, 1 (cell check), 2 (value check), 3 (problem limit), 6 (digest basis).
