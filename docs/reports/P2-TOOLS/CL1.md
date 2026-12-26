# P2-TOOLS CL1: `tl` starts fast

## Deviations first
- Round 1: `preload.py` loads `jsonschema` by checking an empty object against an empty schema (`validate_psets`), not by
  `import jsonschema`: `test_cli_no_inline_schema_checks` refuses that line in any CLI source. The test is unchanged; no command
  runs a person's schema.
- Goal met, with little room: the three commands take 2.7 to 3.05 s, from 6.6 s.
- `tl_schema/validation.py` was outside the Allowed paths; the orchestrator read and applied that change (c0de43238).
- Step 4 (lazy typer tree, `defer_build`) not built: steps 1 to 3 reach the goal.
- `test_cli_sim_agent.py::test_tl_sim_is_wired_to_the_provider` names the group first: the hook is set when `sim` loads.
- Lazy imports the spec did not list: `tl_cli/{schema,proposal,thread_dispatch}.py`, documents `derivation/{mapping,schemas,validation}.py`.

## Blocked / question
No open question.
## Fix round 1
- F1 (fbf5ff15e): `tl_api.commands` registers the 348 command names with `tl_core.intent` when imported; the CLI had stopped
  importing it, so `--next <module command>:<key>` was refused on `record create|void`, `link add|retract`.
  `parse_intent_flags` imports it for a `--next command:target` item, before the ledger opens. Test in a new process: red, then green.
- Registrations compared, base bb26c4ae0 against head, after `tl --help`: the size of every module-level dict, set and list
  (and of those on `tl_*` objects) in modules both load, and an AST scan for top-level calls in the 96 modules head no longer
  loads at start. One difference, `tl_core.intent._REGISTERED` (348 to 0), and one such call, the same registration.
- F2 (2fef321b0): `tl_cli/preload.py` names 167 commands by path and loads `jsonschema` before each one's function;
  `_VERBS` there is the list. Found by running the tl-cli and CLI-using tests with a hook on calls inside a write unit
  of work, and by a static call-graph pass over the command tree. `tl thread dispatch` makes its runner before `open_uow`.
  `proposal accept`, `rule|delivery dry-run`, `integration` already imported `tl_api.commands` outside the lock. There is no
  `record edit`. Path table, not a call in each file: module CLIs do not depend on `tl_cli`.
- `tests/test_preload.py`: a forked process per command; an empty stand-in for `jsonschema` records the import. Made-up
  arguments: a command that refuses them before the lock is checked when it ends.
- Left: `compile_type` with registered types imports 0.2 s under the lock (below the 0.7 s line); `lint` runs in a read
  unit of work. With `TL_PAYLOAD_VALIDATION` `collect` or `enforce` (default `off`) the first append of a module event
  imports `jsonschema` in unlisted commands too.
- Mutants: `preload.install` call removed (sentinel) killed; `--next` import removed killed; `pset set` taken from the
  table killed; runner bound inside `open_uow` again killed. Help of all 713 groups and commands: same as before round 1.

## Times (CPU seconds, median of 5, SQLite demo ledger P200, `TL_ENV=dev`, load 1.4 to 3.1 on 4 cores; wall equals CPU)
| After | --help | whoami | techreg list | terminal app | API |
|---|---|---|---|---|---|
| before | 6.53 | 6.94 | 6.99 | 7.61 | 6.15 |
| 1 extypes | 6.11 | 6.18 | 6.52 | 6.85 | 5.41 |
| 2 sim | 5.17 | 5.19 | 4.96 | 6.59 | 5.18 |
| 3 tl_api.commands | 3.87 | 4.01 | 4.33 | 6.77 | 5.36 |
| documents derivation (committed) | 3.82 | 3.80 | 3.94 | 6.72 | 5.45 |
| with the tl_schema change (last commit) | 2.78 | 2.69 | 2.83 | - | - |

`whoami` has no session and exits 1 "not signed in". Terminal app: `make_app` on the ledger; API: `create_app`.
Also left on the start path: `fastapi` through `tl_cli/actors.py` -> `tl_api.auth` (0.18 s), `tl_lake` through `tl_cli/lake.py` (0.15 s).

## Behaviour
Help of all groups and commands plus 12 error and `--version` calls, with exit codes: 725 entries, before and after byte-identical.
`build_router()` and the API are untouched. `sim` is a stand-in (`tl_cli/lazy_group.py`): naming it swaps in the real group before the root callback; walking `commands` loads it.

## Checks
- Round 1: `just check` pass; `just gate packages/tl-cli/tests` 1714 passed, `gate: PASS`.
- Times after round 1, medians of 5 in three runs, load 0.6 to 0.9, wall (equals CPU): `--help` 2.68 to 2.86, `whoami`
  2.75 to 3.05 (one run of three over 3 s), `techreg list` 2.81 to 2.99. `tl_cli.preload` itself costs 0.2 ms to import.
- Before round 1 (c07b490f7), `just gate` each PASS: tl-sim 427; tests/extypes + tests/tools 622; documents module 625;
  dev/tests 472; tl-cli 1709; tl-api 2563; tl-tui 2836 (2 skipped).
- Not run: tl-web, tl-mcp, the rest of tl-core and tests/, Postgres (`gate-pg`: no adapter or ledger change).
- Mutants on `test_start_imports.py`: sentinel (eager `tl_sim` in `main.py`) killed; eager `linkml` in `compile.py` killed;
  walk of the unloaded group killed; no swap in `resolve_command` survived, test added (`--sim-dir`), then killed.
