# Report — P2-RT1-T5a

Branch: `p2/rt1-t5a-demo-seed`   Commit(s): see `git log -2` (code, then this report)

## Deviations
BLOCKED before tests were written: P200 never has concrete scope items, so the route section builds nothing in the standard run and the ticket's two-traveler expectation cannot be met inside Allowed paths (see Open questions). Also, outside the ticket text: (1) route resolution reads the provider's registry, so `route.py` attaches a `LedgerRegistrySource` to a section-local `DirectorySchemaProvider` (the demo's own provider is unchanged); (2) the package is drafted, analysed and submitted by `ipetrov` because `ApproveSchemaPackage` refuses the author; `mokafor` approves and publishes; (3) the seed calls handlers through `World.run`, which skips `require_command_access`, so the words the ticket lists are assumed, not checked, in the seed.

## Changed files
- `dev/seed/demo_project/route.py` (new) — section `route`: publish, two travelers, one offer and accept; prints one line and builds nothing without concrete items
- `dev/seed/demo_project/registry.py` — `"route"` added to `ORDER` after `"progress"`, before `"forms"` (one line)
- `dev/seed/demo_project/__init__.py` — `route` added to the import list (one line)

## Commands and output
```
$ uv sync --all-packages
 + ... (synced; warning only: UV_NATIVE_TLS deprecated)
$ uv run python -m dev.seed.demo_project --db <scratch>/r1.db --objects <scratch>/o1 --sections core,engineering,awp,constraints,requisitions,route
route: no concrete scope items of P200
route: 0 records, 0 events, 0.0s
$ uv run ruff check dev/seed/demo_project/route.py
All checks passed!
$ uv run ruff format --check dev/seed/demo_project/
28 files already formatted
$ uv run python -c "ORDER.index('route'), ORDER.index('progress'), ORDER.index('forms'), ORDER[-1]"
15 14 16 models
```
Scratch check, not committed: the same sections with `scope.COMMODITIES` and `scope.UNIT_OF` patched in memory to add `concrete` (m3):
```
route: 6 records, 26 events, 0.7s
ledger: route.Traveler x2 (concrete-pour v1, steps included; cold-weather-protection excluded by its when),
        quality.Inspection x2 (client-hold), assign.Assignment x1 status Accepted (3 step lines: formwork, rebar, embeds),
        schemareg.SchemaPackage x1 Published; events Traveler.Created x2, Assignment.Offered x1, Assignment.Accepted x1; no Step.* events
```
Not run: `just check`, `just gate ...` and the pin family. The test file was not written.

## Tests added
none (blocked; `tests/tools/test_demo_project_route.py` not created)

## Learnings (proposed)
- The demo P200 scope generator (`dev/seed/demo_project/scope.py`, `UNIT_OF`) has no `concrete` commodity, so any section that needs concrete items sees none in the standard run.
- Publishing a company package does not make it resolvable to route code: `resolve_route` reads `provider.registry()`, which includes ledger packages only when a `LedgerRegistrySource` is attached. The demo's `use_provider(DirectorySchemaProvider(...))` has none.
- `ApproveSchemaPackage` refuses the package's author; the ticket's "administrator publishes" needs a second person for the draft.

## Open questions / Blocked
Blocked: the ticket expects two travelers on the first two `concrete` scope items of P200, but no section creates a concrete scope item (`scope.py` `UNIT_OF` lists piping, structural-steel, insulation, electrical, mechanical-equipment). Fixing this needs one of: (a) add `concrete` to `UNIT_OF` in `dev/seed/demo_project/scope.py` (outside Allowed paths; it moves the awp and constraints draws and the pins that count rows); (b) the route section creates its own concrete scope item (new content, outside the ticket); (c) the ticket accepts the zero-traveler outcome for the standard run and the test checks the no-item line instead. Which one? The code in `route.py` follows the ticket; with a concrete item present it builds the expected ledger (verified in the scratch run above).
