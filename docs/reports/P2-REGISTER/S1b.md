# P2-REGISTER-S1b: the register runs on the module kit (status: blocked, three items below)

## Deviations first
1. Two conformance rules (`offers`, `screens`) fail and three pin tests fail. Both need files outside *Allowed paths*.
2. One latent projector difference for a hand-appended event (Blocked 3).
3. `gate-pg` not run: the SQLite gate is not green.
4. `tests/test_projector.py`: only its docstring changed. `tests/test_spec_and_words.py`: imports and asserts of the deleted
   projector (`ItemProjector` is now `tl_core.kit.projector.KitProjector`; name `techreg_item` asserted). No patch target moved.
5. `module.py` keeps `CONFIDENTIAL` and `projectors()`, read from the spec, for the S1 tests.
6. `tests/item_script.py` holds the recorded script; `test_port_same.py` compares it. `last_seq` is stored as the place of its
   event in the script (Postgres may skip sequence numbers).

## Done
`schema/modules/techreg/kit.yaml`, `_kit.py` (byte-identical on a second `just gen`), `hooks.py` (custom `CreateItem`,
`Item.ClassSet`, `Item.SampleSelected`), `module.py` on `command_rows`/`module_spec`, `projectors/` deleted, `CASE` in
`testing.py`, `test_conformance.py`, `test_inputs_match_model.py`. The record was taken from the hand-written module
(`9aecfeaa3`, before any change) and never re-recorded. No schema, word, route or baseline changed; the pin manifest did not move.
The clients' `kit_command` table now lists `CreateItem` (same dispatcher, same access word).

## Blocked
1. `rule offers: paths has no way to the state 'Superseded'` (same text for `rule screens`). The workflow has `Superseded` and
   `Void`, and no command reaches either until S6. Smallest change, `tl_testkit/kit/conformance.py` `_Suite.states()`:
   when no command acts on the record (`not self.acts()`), return the first state and only those later states that
   `case.paths` names. A scratch monkeypatch of exactly that passed both rules on SQLite.
2. The pin tests count `CreateItem` twice: it is now in `schema_facts.kit_command_names()` and still in the S1 literal term.
   - `packages/tl-api/tests/test_commands.py`: drop the term `1,  # the register module's CreateItem`.
   - `packages/tl-api/tests/test_module_hooks_api.py`: drop `TECHREG_NAMES` and the `techreg` rows added beside `KIT_NAMES`.
3. `Item.Created` is a declared insert, as step 2 says, and C9 allows no conversion on `class`. A payload `class: internal`
   would be stored as that word; the old projector stored NULL. `CreateItem` writes only NULL or `restricted`, and both
   read alike. Accept, or make `Item.Created` custom (about 20 lines of insert in `hooks.py`). S4 (import) must know.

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

## Gates and mutants
- `just check`: red at `tl_schema.compat` (`Permit.Requested`, owner-held). Run by hand after it: `openapi --check` red
  (owner-held), `openapi --compat` and licences pass; ruff, pyright and generated-file checks passed before it.
- `just gate` on the spec's five paths: `2 failed, 498 passed`, FAIL (the two rules of Blocked 1).
- `just pins`: `3 failed, 243 passed` (Blocked 2); hidden-SQL headroom 1,403 (WARN under 2,500, unchanged from S1).
- `pytest --adapters sqlite,postgres` on `test_port_same.py`, `test_projector.py`, `test_conformance.py`:
  `4 failed, 38 passed` (`offers` and `screens`, on each adapter). The recorded script matches on both.
- Mutants on the techreg tests (the two red rules deselected): sentinel (`item_key` source) killed, 11 failures.
  5/5 killed: `own_class` column, dropped `change.tag_id`, `ClassSet` storing `internal`, sample `tables` entry,
  `SampleSelected` leaving `last_seq`.
