# P2-REGISTER-S6a: revise, supersede, void (status: done)

## Deviations first
1. D36: the command is `ReviseRegisterItem` (`ReviseItem` is a materials command). `VoidItem` is declared, so it
   answers in the kit's texts. The spec is corrected for both.
2. Outside Allowed paths, D36: `screens` in `tl_testkit/kit/conformance.py` excuses an action with no terminal
   form for a `json` input, as it does a create; one line in `module-kit.md`; one row in `DEFERRED.md`.
3. `SupersedeItem` returns the old item (the kit suite requires it of an act). The new one is
   `Item.Superseded.by_item_id`.
4. `CASE` makes the parent of its supersede with the record (`_new_parent`): an answer asked between two event
   counts may not append. `tests/kit` S1b, S2a and S5 now use `register_before_s6a.py` (the register with no
   command that reaches `Superseded` or `Void`), so their checks of `moves` and of a missing path stand.

## Readings where the spec is silent (accepted, D36)
- A revise that changes only `source_ref` is a change (`changes` is `{}`).
- A successor copies no `revision`, `local_no` or `source_ref`.
- Credit is copied, or derived again when `values` sets the property the type reads it from.
- A revise keeps the credit unit and derives nothing when the pack's rules are no longer adopted.
- A successor drops the scope-item links the actor may not read, without saying so: naming them would leak.

## For the security review
The bare id of a hidden successor is in `Item.Superseded.by_item_id` of a readable old item: the core scans no
record stream for ids (`SCANNED_STREAM_TYPES`); `Item.Created.parent_id` already behaves so. No key or text
leaks, and the id answers as one never made. A walk row pins exactly this. Smallest change, if wanted: scan
`techreg.Item` (it would hide the whole event from those readers).

## For S6b
- `handlers/create.py`: `create_item(uow, cmd: CreateItem, *, origin="created", item_class=None,
  scope_item_ids=None, layered=()) -> CommandResult`. Add `key_status` and `pattern_code` there.
- `handlers/changes.py`: `revise_item(uow, cmd: Command, item_id, *, revision, source_ref=None, local_no=None,
  credit_qty=None, values=None, key_status=None, pattern_code=None) -> CommandResult`.

## Longest statement
Reference lookup at 500 ids, SQLite: 18,977 bytes in chunks of 200 (19,877 unchunked in the same test). A page
with both reference columns filled is 5 statements.

## Pins moved
`tests/tools/proposable_exclusions.toml` (+3), `test_api_proposals` (sum + 3), `test_commands` (controller
list + 3), `test_module_hooks_api` (words + 3), `test_spec_and_words`, `test_inputs_match_model`,
`data/item_script.json` (the two `SetPsetValues` answers, their two events and two envelope rows), the offers
list in `test_techreg_rows`.

## Open
`dev/permissions.snapshot.json` needs, all `excluded:reserved`, module `techreg`: `ReviseRegisterItem`
`techreg.item.revise`; `SupersedeItem` `techreg.item.revise`; `VoidItem` `techreg.item.void`. Until then
`dev/tests/test_pins_update.py::test_the_permissions_snapshot_is_current` is red.

## Gates and mutants
- `just check`: red at `tl_schema.compat` (`Permit.Requested`, owner-held). By hand: `openapi --check` red
  (owner-held), `--compat` and licences pass; the steps before compat pass.
- `just pins`: 4 failed, 242 passed before the three pins above; those three files then 366 passed. The fourth
  is the snapshot test. Headroom 1,403 bytes, unchanged.
- `just gate` (techreg tests, `tests/kit`, register rows, RT-1 rows, API and MCP walks, scaffold conformance,
  new-module cases, four command-list test files): 899 passed, PASS.
- `just gate-pg` (techreg tests, register rows, `test_s6a_register.py`): 417 passed, PASS.
- Mutants: sentinel (seam call removed) killed; 5/5: guard without `Superseded`, `from` widened on revise, new
  item's class (survived once: added the `Item.Created` class assertion), empty `key_status`, no `ClassSet`.
