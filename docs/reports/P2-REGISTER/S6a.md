# P2-REGISTER-S6a: revise, supersede, void (status: blocked)

## Deviations first
1. WIP commit. At this commit the platform does not load: `ModuleLoadError`, command `ReviseItem` is declared
   by `materials` and `techreg`. See Blocked 1.
2. Not done: `tests/test_changes.py`, the new `tests/kit` file (chunk and statement tests), the walk rows,
   `test_port_same` entries, pin updates, `just check`, `just pins`, the gates, the mutants.
3. `SupersedeItem` returns the old item (id, key, version): the conformance suite requires it of an act.
   The new item is `Item.Superseded.by_item_id`.
4. `CASE` makes the parent of its supersede with the record (`_new_parent`): an answer asked between two
   event counts may not append.
5. Readings where the spec is silent, to confirm: a revise that changes only `source_ref` is a change;
   supersede copies no `revision`, `local_no` or `source_ref`; credit is copied unless `values` sets the
   source property; only scope items the actor may read are copied; a revise keeps the credit unit and does
   not derive when the pack's rules are no longer adopted.

## Blocked
1. Name clash. `materials` has `ReviseItem` (`tl_mod_materials/handlers/items.py`), and command names are
   global. Which name? Proposal: `ReviseRegisterItem`. Everything else is unchanged by the choice.
2. Kit suite. `screens` (`tl_testkit/kit/conformance.py`) builds a terminal form for every act; `revise` and
   `replace` have a json input and so no form, as the spec says: `KeyError`. It already excuses such a create.
   Smallest change, outside Allowed paths: in the loop over `register.acts`, when the name is not in `rows`,
   assert a json input and `continue` (3 lines). Allowed?
3. `VoidItem` as a declared act answers in the kit's texts: hidden or absent `no record with that id`, not
   Active `an item that is Void does not take VoidItem; it needs Active`. The spec's `item not found` and
   `only an Active item can be changed` need it to be `custom` (about 20 lines). Which? As written: declared.

## Checked with a temporary name and suite patch (both reverted, not in the commit)
- Conformance: `15 passed` with the name replaced and the 3 lines of Blocked 2.
- Techreg tests and register rows, before the `r.psets_json` and `CASE` fixes: `182 passed, 14 failed`. The
  failures were 10 conformance rules, 2 pins in `test_spec_and_words.py`, `test_port_same` (the expected
  `SetPsetValues` entry) and `test_the_record_pages_ask_before_they_set_a_class` (the offers list grew).
- A probe of revise then supersede of a restricted weld with an act: values, credit 8, act carried.

## For S6b
- `handlers/create.py`: `create_item(uow, cmd: CreateItem, *, origin="created", item_class=None,
  scope_item_ids=None, layered=()) -> CommandResult`. S6b adds `key_status` and `pattern_code` if it needs them.
- `handlers/changes.py`: `revise_item(uow, cmd: Command, item_id, *, revision, source_ref=None, local_no=None,
  credit_qty=None, values=None, key_status=None, pattern_code=None) -> CommandResult`.

## Snapshot entries (`dev/permissions.snapshot.json`, not edited), all `excluded:reserved`, module `techreg`
`ReviseItem` (or its new name) `techreg.item.revise`; `SupersedeItem` `techreg.item.revise`;
`VoidItem` `techreg.item.void`.

## Pins moved
`tests/tools/proposable_exclusions.toml`: three lines. Longest statement: not measured.
