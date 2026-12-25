# P2-TOOLS CL1: `tl` starts fast

## Deviations first
- **Goal not met as committed: 3.8 to 3.9 s, not 3 s or less.** One import outside the Allowed paths remains:
  `packages/tl-schema/src/tl_schema/validation.py:14` imports `jsonschema` at its top (0.87 s, mostly `rfc3987_syntax`).
  It is reached from `tl_cli/action.py:17` -> `services/proposals.py` -> `services/psets.py:17` -> `tl_schema/conformance.py:56`.
- So the spec's test does not hold `jsonschema` or `rfc3987_syntax` after `tl --help`; `linkml`, `mcp`, `tl_sim`, `tl_api.commands` it does.
- Step 4 (lazy typer tree, `defer_build`) not built: with the change below, steps 1 to 3 reach the goal.
- `test_cli_sim_agent.py::test_tl_sim_is_wired_to_the_provider` now names the group first: the hook is set when `sim` loads.
- Lazy imports the spec did not list: `tl_cli/{schema,proposal,thread_dispatch}.py`, documents `derivation/{mapping,schemas,validation}.py`.

## Blocked / question
4 May `tl_schema/validation.py` import `jsonschema` inside a function? Tried uncommitted: nothing on the start path loads it then.
The change: drop line 14; `lambda: _validator(document)` at line 162; add
`def _validator(document: Any) -> Any:` that imports `Draft202012Validator` and returns `Draft202012Validator(document)`.
Then add `jsonschema`, `rfc3987_syntax` to `ABSENT` in `test_start_imports.py`. (That test run with the change: not run.)

## Times (CPU seconds, median of 5, SQLite demo ledger P200, `TL_ENV=dev`, load 1.4 to 3.1 on 4 cores; wall equals CPU)
| After | --help | whoami | techreg list | terminal app | API |
|---|---|---|---|---|---|
| before | 6.53 | 6.94 | 6.99 | 7.61 | 6.15 |
| 1 extypes | 6.11 | 6.18 | 6.52 | 6.85 | 5.41 |
| 2 sim | 5.17 | 5.19 | 4.96 | 6.59 | 5.18 |
| 3 tl_api.commands | 3.87 | 4.01 | 4.33 | 6.77 | 5.36 |
| documents derivation (committed) | 3.82 | 3.80 | 3.94 | 6.72 | 5.45 |
| with the tl_schema change (not committed) | 2.78 | 2.69 | 2.83 | - | - |

`whoami` has no session and exits 1 "not signed in". Terminal app: `make_app` on the ledger; API: `create_app`.
Also left on the start path: `fastapi` through `tl_cli/actors.py` -> `tl_api.auth` (0.18 s), `tl_lake` through `tl_cli/lake.py` (0.15 s).

## Behaviour
Help of all groups and commands plus 12 error and `--version` calls, with exit codes: 725 entries, before and after byte-identical.
`sim` is a stand-in (`tl_cli/lazy_group.py`): naming it swaps in the real group before the root callback; walking `commands` loads it.
`build_router()` and the API are untouched.

## Checks (at c07b490f7)
- `just check`: pass (pyright 0 errors, OpenAPI check and compat pass).
- `just gate`, each PASS: tl-sim 427; tests/extypes + tests/tools 622; documents module 625; dev/tests 472;
  tl-cli 1709; tl-api 2563; tl-tui 2836 (2 skipped).
- Not run: tl-web, tl-mcp, the rest of tl-core and tests/, Postgres (`gate-pg`: no adapter or ledger change).
- Mutants on `test_start_imports.py`: sentinel (eager `tl_sim` in `main.py`) killed; eager `linkml` in `compile.py` killed;
  walk of the unloaded group killed; no swap in `resolve_command` survived, test added (`--sim-dir`), then killed.
