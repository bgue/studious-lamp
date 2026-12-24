# P2-REGISTER-S6b: the register import (status: done)

## Deviations first
1. `test_changes.py`: the revise that changed an allocated weld's `local_no` (FW01 to FW09) is now refused by the
   S6a review addition (Q16); that test keeps the number, and two new tests pin the refusal and the free cases.
2. Consequential pins outside `techreg`: `proposable_exclusions.toml` (+1), `test_api_proposals` (sum + 1),
   `test_auth_review`, `test_api_document_controller`, `test_commands`, `test_module_hooks_api` (word + 1).
3. `openapi --check` is red (one more command; additive, `--compat` passes). Not refreshed.
4. `tl-cli` is a dependency of `tl-mod-techreg` as well as `tl-extract`.
5. `tests/kit/test_s1b_suite.py`: its "register with only the create command" filtered on "no target", which
   the import command also is; it now names `CreateItem`. Same register as before.

## Readings where the spec is silent
- The viewer filter is in the item statement (`not_hidden`), so there is no id list to chunk.
- "Composed or allocated": the type numbers from the parent (import or field rule), so a new `local_no` must read
  `{parent}-{local_no}`. With no adopted rules, the old key's shape decides.
- A changed row needs a revision label, from the file or the item (`Item.Revised` requires it): else `<col>: blank`.
- A type whose import rule is `allocated` (none in the pack) refuses new rows with the create text for a given key.
- A blank cell changes nothing on an existing item. Scope item and `parent` of a removed item are not compared.
- A missing required property set is `<column>: blank`. Nothing to write: `the file changes nothing`.
- CSV line numbers are the file's; XLSX line numbers count kept data rows (blank rows are not seen).
- The run name is the file's stem. New items carry no `source_ref`.

## Map format (`--map PATH`; T02b writes the files)
```yaml
name: welds
item_type: piping.weld        # or one column with `to: type`
columns:
  - {column: Iso, to: parent}            # the parent's key
  - {column: Weld, to: local_no}
  - {column: Rev, to: revision}
  - {column: Size, to: psets.weld.size_in, type: decimal}
ignore: [Remarks]
```
`to`: `type key local_no parent revision credit_qty scope_item psets.<pset>.<property>`. `type` (property columns
only): `string` (default), `decimal`, `int`, `bool`. Unknown keys are refused; `key` or `local_no` must be mapped.

## Additions
- Command `ApplyRegisterImport` (`techreg.import`, excluded:reserved): `pack mapping rows plan_digest skip_invalid
  run`; `rows` are `{line, cells, unreadable}`. API command and CLI verb `apply-register-import`. No new event.
- `tl techreg import FILE --pack --map --project [--sheet] [--apply] [--skip-invalid] [--actor]`.
- `NumberingRule.pattern`; `create_item(..., key_status, pattern_code)`; pure `values.py` shared by revise and plan.

## Timings and longest statement (2,000 new welds, SQLite, 4 cores, load about 10)
Plan 0.15 s; apply 21 s; replan of the applied file 0.23 s. A plan is 4 statements; the longest is 14,426 bytes.
Hidden-SQL headroom 1,403, unchanged.

## Open
`dev/permissions.snapshot.json` needs (until then `test_the_permissions_snapshot_is_current` is red):
```json
"ApplyRegisterImport": {"delegation": "excluded:reserved", "module": "techreg", "word": "techreg.import"}
```

## Gates and mutants
- `just check`: ruff, format, pyright, codegen, pin manifest, compat pass; `openapi --check` red (deviation 3);
  `openapi --compat` and licences run by hand, pass. `just pins`: 247 passed, 1 failed (the snapshot test).
- `just gate` (techreg tests, `tests/kit`, register rows, API and MCP walks, command-list and CLI group files,
  new-module cases, two `tests/tools` files): 1192 passed, PASS. `just gate-pg` (techreg tests, register rows):
  479 passed, PASS. An earlier gate run with all of `tests/tools`: 1485 passed, 1 failed (fixed: deviation 5).
- Mutants: sentinel (new rows dropped) killed; 5/5 killed: viewer filter on `existing`, digest check,
  `taken_keys` limited to readable, row cap, class from the parent.
