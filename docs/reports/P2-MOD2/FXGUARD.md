# Report — P2-MOD2 FXGUARD (fixtures after the S6 write guard)

Branch: `p2/mod2-fx-guard-fixtures` (from `p2/mod2` 6467bed50)

## Deviations
- `test_viewer_bytes.py` failed for a different cause than the guard: no `xref` is written there. S5 made `models.view` an agent action, so the agent `bot` now reads the public file (200); the test still expected the 404 (S4's premise "not an agent action"). Fixture fixed to the S5 fact: every reader, the agent too, reads the public file; the restricted file is still the one 404 for user, agent and simulator. The helper `let_agents_view_models` stays (a docstring says it is now redundant).
- Allowed path used for `tl_testkit`: `packages/tl-testkit/src/tl_testkit/models/world.py` (one new helper). No guard, product code, or `test_xref_guard.py` change.

## Cause
The guard (`tl_mod_models.xref_guard.check_xref`) refuses an `xref` write whose model or drawing does not exist, is hidden from the writer, is stricter than the record, or whose columns disagree (kind missing, fragment not canonical or another document, `document_id` not an id, page out of range). S4 and S5 fixtures wrote such values on purpose, to prove the reader side.

## Fix
- Where the guard accepts the value, the fixture already made the real record (`world.stored`, `world.register`, a real document): unchanged, still guarded.
- Where a test needs a value the guard refuses, the guard cannot be bypassed or patched, and none is: it runs in `_set_pset_values` for every `SetPsetValues` while the Models module is installed, and no write path (command, handler) skips it. The lowest honest path is the one S1 pinned: a ledger written where the Models module (so its guard) is not installed, the same public command and ledger write. `tl_testkit.models.world.without_xref_guard()` is `use_modules(every installed module but Models)`; a value written inside it is what an older deployment, an import, or a later-retired world would hold. The model records the tests point at are still created first through the Models commands. The reader (locator, `locations_for`, MCP tools) then runs with Models installed, as in production.
- "Write the value, then retire the model" was not used: a retired model is still referable (S6, "not checked"), and a restricted target for a public record cannot be reached by retiring anything (no command takes a class, Q1 A). A hidden-target twin through a restricted record changes what the user and agent readers see (the record is itself hidden), so the one-answer proof needs the stale write.
- Stale writes (through `put_stale_xref`, or `raise_record(stale=True)`): test_xref_locator.py (fragment disagrees x4, no kind, bad or oversize columns x6, secret model, missing model), test_locations.py (hidden model, missing model, hidden drawing, secret model in the end-to-end test), test_models_tools.py (`K-SECRET`, `K-MISSING` in `Setup`: fixes the 11 setup errors).

## Run
```
just check                       -> all steps passed
just gate <4 files + test_xref_guard.py>      
just gate-pg test_xref_locator.py test_locations.py test_viewer_bytes.py 
```
just gate (5 files): part 1: exit 0, 179 passed in 171.91s; gate: PASS
just gate-pg (locator, locations, viewer_bytes): part 1: exit 0, 162 passed in 451.29s; gate: PASS

## Mutation
- sentinel: `without_xref_guard` made a no-op (guard stays installed): killed, test_xref_locator.py 12 failed, 15 passed (the same 12 as the red run). Restored.
- n/5: none run (the spec asks for one sentinel; the guard is untouched).

## Candidate learning
A reader-side test that needs a value its module's write guard refuses writes it with the guard's module absent (`without_xref_guard`), never by loosening the guard; a pin that says "X is not an agent action" moves with the allow line that flips it (S4 vs S5).
