# P2-REGISTER-S1b: the register runs on the module kit (status: done)

## Deviations first
1. Paths added by ruling: `tl_testkit/kit/conformance.py` (`_Suite.states()` only), `tests/kit/test_s1b_suite.py`,
   `tl-api/tests/test_commands.py`, `tl-api/tests/test_module_hooks_api.py`.
2. `tests/test_projector.py`: only its docstring changed. `tests/test_spec_and_words.py`: imports and asserts of the deleted
   projector (`ItemProjector` is now `tl_core.kit.projector.KitProjector`; name `techreg_item` asserted). No patch target moved.
3. `module.py` keeps `CONFIDENTIAL` and `projectors()`, read from the spec, for the S1 tests.
4. `tests/item_script.py` holds the recorded script; `test_port_same.py` compares it. `last_seq` is stored as the place of its
   event in the script (Postgres may skip sequence numbers).

## Done
`schema/modules/techreg/kit.yaml`, `_kit.py` (byte-identical on a second `just gen`), `hooks.py` (custom `CreateItem`,
`Item.ClassSet`, `Item.SampleSelected`), `module.py` on `command_rows`/`module_spec`, `projectors/` deleted, `CASE` in
`testing.py`, `test_conformance.py`, `test_inputs_match_model.py`, `test_class_words.py`. The record was taken from the
hand-written module (`9aecfeaa3`, before any change) and never re-recorded. No schema, word, route or baseline changed;
the pin manifest did not move. The clients' `kit_command` table now lists `CreateItem` (same dispatcher, same access word).

## Rulings applied
- Q1: a record no command acts on is asked for its first state and the states `paths` names. A record with an acting
  command is refused as before. S6 adds acts on items, so the full rule returns by itself.
- Q2: `CreateItem` is counted once, as a kit command. `test_module_hooks_api` asserts the pair `CreateItem`,
  `techreg.item.create`. The third red pin was `test_commands::test_every_command_in_the_table_has_a_route`.
- Q3: `Item.Created` stays a declared insert. `test_class_words.py`: a hand-appended `internal` answers each reader as NULL
  does (hidden, list, get, history, events, links) and a child under it stores NULL. `secret`, `privileged`, `Internal`
  and empty text: nothing refuses them at append (the old projector raised in `normal()`); the row is stored and hidden
  from every reader, the cleared one and the admin too.
- For S6 import: it must write `class` through `classes.normal`.

## Hand-written lines (before at `bb20b1690`, after)
| File | Before | After |
|---|---|---|
| `module.py` | 75 | 42 |
| `projectors/__init__.py` | 177 | 0 |
| `hooks.py` | 0 | 62 |
| `testing.py` | 236 | 269 |
| `commands.py` | 74 | 74 |
| `kit.yaml` (declaration) | 0 | 67 |

`_kit.py` (generated): 197 lines. `handlers/` unchanged.

## What the grammar could not say
Stored NULL for `internal` (a conversion on a hiding column); FW allocation before the create; delete-then-insert of one
sample per item and exam; the model's text and property-set validators.

## Gates and mutants, at `031eec5fe`
- `just check`: stops at `tl_schema.compat` (`Permit.Requested`, owner-held); the steps before it pass. Run by hand:
  `openapi --check` red (owner-held), `openapi --compat` and licences pass.
- `just pins`: `246 passed`, PASS; hidden-SQL headroom 1,403 (WARN under 2,500, unchanged from S1). Run on the tree
  committed as `031eec5fe`.
- `just gate` on the spec's five paths, `test_commands.py`, `test_module_hooks_api.py`, `test_api_proposals.py` and
  `test_web_imports.py`: `895 passed`, PASS.
- `just gate-pg packages/tl-modules/techreg/tests tests/confidentiality/test_techreg_rows.py`: `151 passed`, PASS.
- Mutants on the techreg tests, run at `418629c41` with the then red `offers` and `screens` deselected: sentinel
  (`item_key` source) killed; 5/5 killed: `own_class` column, dropped `change.tag_id`, `ClassSet` storing `internal`,
  sample `tables` entry, `SampleSelected` leaving `last_seq`.

## Blocked
Nothing.
