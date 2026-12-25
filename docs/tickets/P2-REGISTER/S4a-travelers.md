# S4a travelers on register items   kind: piece   review: full (in SR1, SR4, SR5)   base: p2/register
Branch `p2/register-s4a-travelers`, worktree `/home/user/wt/register-s4a`. Depends: U0a (merged). Builds beside S3; **merges after S3** (S3 hides the chains a traveler opens).
Contract: design 1.5, 2.3, 3.5; ADR-0051 d1, d2; D11, D16, D22, D31, D38. Report of U0a: `docs/reports/P2-QUAL/U0a.md` (read its last section).

## Read first
`tl_core/modules.py` `TravelerSubject`, `ModuleSpec.traveler_subjects`; `tl_mod_route/{subjects.py,handlers/create.py,route_source.py,commands.py}`; `tl_mod_techreg/{module,rules,hooks,errors,names,testing}.py`,
`handlers/{common,classify}.py` (the class walk goes through the viewer filter), `schema/modules/techreg/kit.yaml`; `tl_schema/packages.py` `ItemTypeDef`, `tl_schema/lint.py` `item_type_issues`;
`dev/seed/demo_project/data/co.acme.techreg.piping@1.0.0.yaml`; `docs/build-spec/module-kit.md` sections 2 and 3.

## 1. Subject entry, `tl_mod_techreg/traveler_subject.py`: `ITEM_SUBJECT`, declared in `spec()` as `traveler_subjects=("tl_mod_techreg.traveler_subject:ITEM_SUBJECT",)`
- `values(conn, id)`: `key`, `item_type`, `revision`, `credit_qty`, `credit_unit`, and `psets.<pset>.<property>` (standard layer, `tl_core.projection.pset.flatten`); unset ones left out.
- `subtype_field="item_type"`, `quantity_field="credit_qty"`,
  `reserved=("key","item_type","revision","credit_qty","credit_unit","psets.","samples.")` (every name `values` may return, set or not; `samples.` is REG-2's).
- `iwps`: item, `belongs_to` scope item, `belongs_to` IWP, ids ordered, retracted links out. The route filters type and visibility: this returns candidates only.
- The route calls `values` and `iwps` only after its own `load_record` (hidden equals missing). Nothing else in techreg calls them.
- `values` refuses (the only door both `CreateTraveler` and `CreateTravelers` share): the item is not Active (`MSG_NOT_ACTIVE`), its pack is gone (`MSG_PACK_GONE`),
  or a value named in `required_values` of its type is missing or empty text (`MSG_REQUIRED_VALUES = "a required value is missing: {names}"`, the pack's property names only).
  `UnsupportedRecordTypeError`, as the other state refusals.
## 2. `required_values` (D31)
`ItemTypeDef.required_values: list[str]` (`<set>.<property>`, default empty, bounded as `required_psets`); lint T009 (a property of a set of this package that applies to `techreg.Item`);
`ItemTypeRule.required_values`, mapped in `rules._as_rule` and read with `item_rule`. A package without the list behaves as today.
## 3. Command `CreateTravelers` (custom, target record `under`, `from: [Active]`, word `route.traveler.create`, `delegation: excluded:reserved`)
- Items: `under` and every Active item below it, walked level by level on `cur_techreg_item.parent_id`, **each level filtered with `confidentiality.not_hidden_for` in its SQL before anything is counted**.
  Take those whose item type has a `route` and that have no live traveler (read through `is_hidden`-filtered SQL; S3's `subject_reads` is not on your base).
- More than 100 to make: refused, `"{count} travelers would be made; one act makes at most 100; choose a smaller item"` (count of visible items). None: `NoChangesError`.
  Measure one act of 100 on Postgres; over 5 s, lower the cap and say so.
- Each: `handle_create_traveler(uow, CreateTraveler(...))` imported from `tl_mod_route` (the command is not proposable, so `run_nested_command` cannot run it), same actor, scope, correlation id.
  `route_package` = the version in force of the item's pack, `route_id` = the type's `route`, `route_version` = the highest of that id there. All or nothing.
- `tl-mod-route` goes into `tl-mod-techreg`'s dependencies (`uv sync --all-packages`; commit `uv.lock`).
- The word is another module's: prove with a test that `require_command_access` accepts a holder with `route.traveler.create` and refuses one without it. If it cannot, **stop and report**.
## 4. Pack 1.1.0: `dev/seed/demo_project/data/co.acme.techreg.piping@1.1.0.yaml`
1.0.0 plus on `piping.weld` `route: cs-butt-weld` and `required_values: [weld.size_in, weld.weld_type, weld.shop_or_field, weld.pwht_required]`, and the `routes` section of design 3.5.
If publish refuses `when: samples.rt`, drop the `nde` step, spread its weight, say so. 1.0.0 is not edited; the seed generator is not touched.

## Must hold (tests: `techreg/tests/test_travelers.py`, `tl-schema/tests` for T009)
1. `test_the_registered_entry_resolves_in_a_full_install`: `resolve_traveler_subjects()` with every installed module holds `techreg.Item`, and a scope-item `CreateTraveler` still works (a broken entry stops all of them).
2. A traveler on a weld: route from the pack, `pwht` in or out by the value, the visual hold planned; a second one refused; an input named `psets.weld.size_in` or `samples.rt` refused.
3. Refused: a superseded and a void item; a missing required value (both doors).
4. `CreateTravelers` on an iso with welds under it and under a spool: all made, IWP set from the scope item; re-run makes none.
5. A restricted iso under `under`: its welds are neither made, counted in the refusal text nor named; a restricted `under` answers as an absent id (internal reader and agent).
6. The cap; the word; `test_publish_section`/`test_piping_pack` of 1.0.0 unchanged; 1.1.0 publishes and adopts.
The kit conformance suite needs a `KitCase` for the new command (`testing.py`); `just gen` writes the rest.

## Owner-class (report; no baseline refresh)
`required_values` changes the package format (schema-package gate, additive). The new command moves the permissions snapshot (the orchestrator adds the entry, D34),
`proposable_exclusions` (add the `excluded:reserved` row) and the agent-command count (print the signed diff).

## Allowed paths
`packages/tl-modules/techreg/**`, `schema/modules/techreg/**`, `packages/tl-schema/src/tl_schema/{packages,lint}.py` and their tests, `packages/tl-schema` generated files,
`dev/seed/demo_project/data/co.acme.techreg.piping@1.1.0.yaml`, the exclusion and recorded-count files a new command moves, `uv.lock`, generated files of `just gen`, `docs/reports/P2-REGISTER/S4a.md`.
Not `packages/tl-modules/route/**` (S3 works there). Not the viewer paths.
## Gates
`just check` (green on the base; the permissions snapshot is the one red allowed, name it); `just gate packages/tl-modules/techreg/tests packages/tl-schema/tests packages/tl-modules/route/tests tests/confidentiality/test_rt1_walk.py`;
`just gate-pg packages/tl-modules/techreg/tests/test_travelers.py`; `just pins`.
## Mutants (sentinel plus 5)
level filter removed; Active refusal removed; required-value check removed; `samples.` dropped from `reserved`; cap removed.
## Report
`docs/reports/P2-REGISTER/S4a.md`, <= 50 lines.
