# P2-REGISTER-S1b — port the spine to the module kit (`kit.yaml`, projector, spec)

Status: ready once the kit's whole suite and security review are done and p2/kit (with K1 and S12) is merged into `p2/register` (r3, 2026-12-22)
kind: piece
tier: builder
review: full
Labels: core, confidentiality
Branch: `p2/register-s1b-kit-port`; worktree `/home/user/wt/register-s1b`. No schema change; no new word, route or surface.

## Goal
`techreg` is a kit module: its projection and `ModuleSpec` come from `schema/modules/techreg/kit.yaml`, with the same events, rows,
API answers and refusals as S1. There is **no allowed difference**. `CreateItem` stays custom (FW allocation needs the record id before the create).

## Context (at most 10)
`docs/build-spec/module-kit.md`; `docs/reports/P2-KIT/S8.md` (the port pattern); `docs/reports/P2-REGISTER/S1.md` (words, columns, events);
`schema/modules/scaffold/kit.yaml`; `packages/tl-modules/scaffold/src/tl_mod_scaffold/{module,hooks}.py`;
`packages/tl-core/src/tl_core/kit/{module,engine,projector}.py`; `packages/tl-modules/techreg/src/tl_mod_techreg/{module.py,projectors/__init__.py}`;
`schema/modules/techreg/events.yaml`.

## Allowed paths
`schema/modules/techreg/kit.yaml` (create); `packages/tl-modules/techreg/**` (including `_kit.py` from `just gen`, `hooks.py`);
generated output of `just gen`; `tests/pins/manifest.json` if `just gen` moves it; the report. Anything else stops.

## Steps (commit after each)
1. **Record first**, from the hand-written module, before any other change: `packages/tl-modules/techreg/tests/data/item_script.json`
   holds, for one scripted life (create top, child, composed, `FW01`/`FW02`, with psets and scope item; each refusal of
   `test_create_item`; one appended event of each of the six other types; `SetPsetValues` and a link on a `Superseded` and a `Void` item),
   every event (type, payload, ids normalised), every row of `cur_techreg_item` and `cur_techreg_sample` with `last_seq`, the envelope rows
   and each refusal (class, text). Green on both databases. Never re-recorded.
2. `kit.yaml`: `module: techreg`, `delegation: excluded:reserved`; record `Item` (noun `item`, `hidden: {own_class: class}`,
   `while_open: [SetPsetValues]`; **no `closed`**, no slug, no columns yet). Events: `Item.Created` insert;
   `Revised` (`change.*` for the columns of `REVISABLE`), `Superseded`, `Voided`, `ReconfigFlagged` update; `ClassSet` `custom`,
   `tables: [cur_techreg_item]` (it stores NULL for `internal`, through `classes.normal`; without `tables` the compiler refuses the record: nothing would fill `class`); `SampleSelected` `custom`, `tables: [cur_techreg_sample]`.
   `CreateItem`: `custom: Item`, word `techreg.item.create`, `event: Item.Created`, inputs = every field of the model
   (`values` of `kind: json`; `parent_id` a record input of `techreg.Item`, `in: [Active]`).
3. `hooks.py`: `KitHooks(handlers={"CreateItem": handle_create_item}, events={...the two custom events})`. Each custom event function moves
   `last_seq` of the rows and envelope it writes, as the old projector did (the kit does that only for declared operations).
   `module.py`: `command_rows(KIT, (commands.CreateItem,), HOOKS)` and `module_spec(KIT, ...)`; keep the name `TECHREG_COMMANDS`.
   The hand-written model stays (its text and pset-name validators are rules); a test asserts its fields equal the declared inputs.
4. Delete `projectors/`. Add the `KitCase` (`testing.py`) and `tests/test_conformance.py` (`kit_tests(CASE)`): `unreached` names the six
   events with the piece that will append them (S4 `ReconfigFlagged`, S5 `ClassSet`, S6 `Revised`/`Superseded`/`Voided`, REG-2 sample).

## Differences
None. The projector name stays `techreg_item`; `parent_id` `in: [Active]` narrows a picker only (the custom handler decides, as before).
Any other difference found is *Blocked*, not a note.

## Tests
S1's tests stay and pass; only imports and patch targets of the deleted projector change (list each). New: `test_port_same`
(the recorded script, both databases, every recorded value read), `test_inputs_match_model`, `test_conformance`.
The five-reader rows of `tests/confidentiality/test_techreg_rows.py` pass unchanged.

## Mutation (sentinel + <= 5, 3 lines)
`hidden.own_class` column; a dropped `change.*` entry; `ClassSet` storing `internal`; the sample `tables` entry (rebuild);
a custom event that leaves `last_seq`.

## Gate
```
just gen
just check        # red only at tl_schema.compat and openapi --check (owner-held; refresh nothing)
just pins
just gate packages/tl-modules/techreg/tests tests/kit tests/confidentiality/test_techreg_rows.py tests/confidentiality/test_hidden_sql_equal_old.py tests/services/test_modules.py
just gate-pg packages/tl-modules/techreg/tests tests/confidentiality/test_techreg_rows.py
```
`_kit.py` must be byte-identical on a second `just gen`.

## Report
`docs/reports/P2-REGISTER/S1b.md`, <= 60 lines: deviations first; hand-written lines before and after per file; anything the grammar could not say.

## Escalation
The compiler refuses something step 2 asks, or a conformance rule cannot pass without editing `tl_core.kit`, `tl_testkit` or `tl_schema`:
write the exact refusal and the smallest change under *Blocked* and stop. Never edit a test to hide a difference.

## Blocked
(builder writes here)

## Decision
(supervisor writes here)
