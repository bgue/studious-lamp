# P2-KIT-S12 — lists that repeat the schema become checks

kind: piece | labels: tests | review: full | last (after S5 and S8, which edit two of these files; may slip past the increment) | branch `p2/kit-s12-pins`

## Goal
Adding a module no longer means editing typed lists and counts whose content is already in the schema. Each becomes a check
that reads the YAML itself, with code that does not go through the generator it judges, so it still catches a generator that
drops something.

## The lists
`packages/tl-schema/tests/`: `test_generate.py` (`STATIC_KEYS`), `test_ddl.py:53`, `test_ddl_views.py:118`,
`test_offline_classes.py` (count); `tests/services/`: `test_modules.py:146`, `test_modules_offline.py:110,132`,
`test_module_role_seams.py:69`; `packages/tl-api/tests/`: `test_api_proposals.py:238`, `test_commands.py` (about line 84),
`test_module_hooks_api.py`; settings key counts; `tests/pins/manifest.json` (committed derived counts).

## Not touched (people review these)
Access words, delegation marks, proposal exclusions, `dev/permissions.snapshot.json`, feed `POLICY_EVENT_TYPES`,
`SUBJECT_LINKS` and its count pins, `valid_time_baseline.toml`, `reserved.py`, `unlisted.py`, `IN_TREE_SURFACES`, `MCP_ACTIONS`.

## Allowed paths
The files above, `packages/tl-testkit/src/tl_testkit/schema_facts.py` (create: reads module names, record types, tables,
events and offline classes from the YAML with a plain YAML loader), `dev/tools/gen_pin_manifest.py` and its tests,
`docs/reports/P2-KIT/S12.md`.

## Rules
1. No test function is deleted or renamed and none asserts less: for each list the report shows the old set equals the derived
   set today, and one mutant (drop a table, a type, an event from the generator's output) that the new check kills.
2. `schema_facts` imports nothing from `tl_schema.generators`.
3. Where a count says something the set does not (a floor against an empty parse), keep a floor.
4. Leave a list alone and say why when the derived form would only compare a thing with itself.

## Gate
`just check`; `just gate packages/tl-schema/tests tests/services dev/tests`; `just gate packages/tl-api/tests`; `just pins`.
