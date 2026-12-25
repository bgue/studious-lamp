# P2-REGISTER S4c: `CreateTravelers`, many travelers in one act (status: built)

## Deviations first
1. **The cap is 15, not 100.** One act of 100 took 25.6 s on Postgres (24.6 s after `ANALYZE`), 20 took 5.3 s, 15
   took 4.3 s; SQLite takes 6 s for 100. About 13 of the 25 s are the 201 `is_hidden` statements (`CreateTraveler` and
   the nested `PlanInspection`), in `tl_core` and the route module, which this piece may not touch.
2. `tests/kit/test_s2a_suite.py` (outside Allowed paths) is edited: its full register case walks the new command, so
   it takes `case_world` (a package with a route); the "create without a form" test takes the register without
   `CreateTravelers`, which has no `json` input and so must have a form.
3. The handler is added to the hooks in `module.py`, not in `hooks.py` (S4b's file). S4b merges cleanly there.
4. The kit's generated create form now offers "Create travelers" in the terminal and web register to anyone with
   `techreg.item.create`; the route word is checked when it runs.

## Built
- `handlers/travelers.py`: `CreateTravelers` as D40 says. Route word first (`require_command_access` on a
  `CreateTraveler`), then `under`, then the walk; class filter in the SQL of each level (chunks of 200).
- `tl-mod-route` is a dependency of `tl-mod-techreg`; `docs/reference/openapi.json` regenerated (additive).
- `testing.py`: `ROUTED`, `case_world`, a one-step route in the test package, the `KitCase` answer.

## Readings where the spec is silent
- The walk goes through a superseded or void item: an Active item under it is still under `under`.
- A refusal of any item keeps its class and reads `<key>: <text>`.

## Open
- A live traveler the actor may not read on a readable item (the traveler keeps its class when the item is lowered)
  is not in `live_step_states`; `CreateTraveler` then refuses the whole act as "not found", naming the item.
- The same for a traveler whose route no longer resolves: the act refuses with "exists", naming the item.
- The cap: raising it needs a cheaper `is_hidden` on Postgres, or one visibility answer per act.

## Owner-class (nothing refreshed)
- `dev/permissions.snapshot.json` needs
  `"CreateTravelers": {"delegation": "excluded:reserved", "module": "techreg", "word": "techreg.item.create"}`.
  Until then `test_the_permissions_snapshot_is_current` is red (in `dev/tests` and `just pins`).
- `tests/tools/proposable_exclusions.toml`: +1 row. Agent-command sum in `test_api_proposals.py`: +1.
- Word list in `test_module_hooks_api.py`: +`CreateTravelers`.

## Gates
- `just check`: green (rc 0); the event baseline note is stale but additive, as before.
- `just gate` techreg tests: 448 passed, PASS. `just gate-pg test_create_travelers.py`: 22 passed, PASS; the
  conformance suite on Postgres passed with it in an earlier run (54 passed, before the cap change).
- `just gate` route tests, RT-1 walk, register rows, five API command files: 1188 passed, 5 failed, all in the new
  test file (fixed since; the file is in the two runs above).
- `just gate tests/kit`: 318 passed, PASS. CLI kit, web register and TUI register files: 224 passed, PASS.
- `just gate dev/tests`: 471 passed, 1 failed (snapshot). `just pins`: 247 passed, 1 failed (snapshot); hidden-sql
  headroom 1217, unchanged (warning below 2500).
- Not run: the full suite, `tl-mcp`, `tl-lake`.

## Mutants (`test_create_travelers.py`; 5/5 killed, sentinel killed)
| Mutant | Failed |
|---|---|
| sentinel: nothing due | 7 |
| route permission check removed | 1 |
| level filter removed | 1 |
| Active filter removed | 2 |
| cap removed | 2 |
| live-traveler check removed | 2 |
