# P2-KIT-S8 — scaffold runs on the kit

kind: piece | labels: core, access | review: full | wave 2 (needs S1 to S4) | branch `p2/kit-s8-scaffold`

## Goal
`tl_mod_scaffold.module.spec()` is the kit's. The hand-written commands, handlers, guards and projectors are gone. Every
existing scaffold test passes with what it asserts unchanged, and events, tables and API answers are the same.

## Context
The whole of `packages/tl-modules/scaffold`, the reports of S2, S3 and S4, `docs/build-spec/module-kit.md` section 1.
Importers outside the package: `tl_testkit/scaffold/scaffold_world.py`, `tl_testkit/webhooks/scenario.py`,
`dev/seed/demo_project/scaffold.py`, `dev/accept/P2-I4B/S1.py`, `dev/demos/p2_i4b_demo.py`, `tests/services/test_module_role_seams.py`,
`tests/kit/`. (`test_module_hooks_api.py` is S5's: keep the names it imports.)

## Allowed paths
`packages/tl-modules/scaffold/**` (what existing tests assert is unchanged; imports, construction and patch targets may
move: `ScaffoldProjector()` becomes `KitProjector(KIT, HOOKS)` and its type and `.handles` follow, `handlers.scaffold._hidden`
becomes the name in `hooks.py`; list each in the report), the importers above (imports and
call sites only), `packages/tl-api/src/tl_api/routes/scaffold.py` (body only: paths, parameters and models stay),
`tests/kit/**` (`test_contract.py`: its oracle becomes values recorded in step 1 from the old module, same assertions), `docs/modules/scaffold/README.md`, `docs/reports/P2-KIT/S8.md`.

## Steps
1. **Record first.** Before any change, write `tests/kit/data/scaffold_script.json`: the events (ids by order), rows and API
   answers of the full script of S2 and S3 on the old code, with the old models' schemas, `STATES` and words. The oracle tests of S2, S3 and S4 compare with it from now on.
2. `module.py`: `COMMANDS = command_rows(KIT, MODELS, HOOKS, errors)`, `SCAFFOLD_COMMANDS = COMMANDS` (importers read it),
   `spec() = module_spec(KIT, COMMANDS, commands="tl_mod_scaffold.module:COMMANDS", hooks=HOOKS, read_routers=..., reports=...)`.
3. Delete `commands.py`, `handlers/`, `projectors/`, `guards.py`. Import models from `_kit`. A name another file imports moves
   to `hooks.py` or `rules.py`; leave no re-export file.
4. `views.py` keeps its public functions and row classes (published API, D4) as adapters over `tl_core.kit.reads`; the SQL goes. The old
   exports keep their twelve columns.
5. `errors.py` stays: its classes carry the API codes.
6. Count lines before and after for E3 and put the table in the report.

## Rules
- A behaviour that differs is a finding, not a fix in the test: stop and report it with the event or answer that differs.
- The scaffold record now offers actions (`actions` was empty): the one intended change. Tests that pin "no actions" for a
  scaffold: list each, change it to the offered set, and say so under *Deviations*.
- `ScaffoldProjector`'s name stays the rebuild name (`KIT.projector`).

## Tests
All existing scaffold tests; the recorded comparison on both databases; a rebuild from an old ledger; the demo and the seed.

## Gate
`just check`; `just gate packages/tl-modules/scaffold/tests tests/kit tests/services tests/reports`; `just gate packages/tl-api/tests`;
`just gate-pg tests/kit packages/tl-modules/scaffold/tests`; `bash dev/demos/P2-I4.sh` (the scaffold clauses); `just pins`.
