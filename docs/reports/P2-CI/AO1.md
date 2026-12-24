# P2-CI-AO1 the API description does not depend on load order

Deviations: none in scope. The spec names four modules with `("admin", "controller", "user")`; there are five
(correspondence, cost, documents, schedule, schemareg). None reaches the document, so none was changed.

Code commit: `7d695b5de`.

## Done
- `("out", "in")` in `materials/handlers/movements.py` and `correspondence/domains.py`.
- `tl_api/openapi.py`: `--compat` (and the refusal in `--baseline`, same function) sorts every `enum` list on both
  sides before the diff. Nothing written to a file is sorted.
- `tests/contract/test_literal_order.py`: one order per set of `Literal` values in `packages/*/src`.
  Named exceptions: `tl_mod_models/tools.py` (viewers, not touched), `tl_tui/trace_text.py` (TUI cycle order, not in
  the document), the five `Access` aliases (type a command spec field, not in the document).
- Tests in `test_openapi_baseline.py`: reordered, removed and added values, plain, in `anyOf`, nested.

## Documents
- `openapi.json`: 2 lines, `Movement.direction` enum `"in", "out"` to `"out", "in"`.
- Baseline, not committed: `just openapi-baseline` would change the same 2 lines
  (`Movement.direction` enum in `docs/reference/openapi.baseline.json`) and nothing else. `--compat` passes without it.
- With `tl_mod_models.tools`, `tl_tui.trace_text` or `tl_mod_cost.commands` imported first, `--check` and
  `--compat` both return 0. Before the change the first of these failed `--compat` on `Movement.direction`.

## Commands
- `just check`: exit 0.
- `just gate packages/tl-modules/techreg/tests packages/tl-api/tests/test_openapi*.py tests/contract
  packages/tl-modules/materials/tests packages/tl-modules/correspondence/tests`:
  `part 1: exit 0, 1512 passed in 597.16s (0:09:57)`, `gate: PASS` (no memory cap: systemd-run unavailable).

## Mutants
- Sentinel (`breaking_changes` returns `[]`): killed, 5 failed.
- Item 2 (`_sorted_enums` does not descend into lists): killed, 2 failed (`any_of`, `nested`). 1/1.

## Note
The excepted files are a remaining exposure: a later `Access | None` written with a module's alias could again
decide the order of `PlannedCommand.access`. Unifying the five aliases would remove it.

## Blocked
Nothing.
