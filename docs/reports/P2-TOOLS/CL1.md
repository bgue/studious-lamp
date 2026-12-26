# P2-TOOLS CL1: `tl` starts fast

## Deviations first
- Round 2: `record show`, not `techreg list`, is the second read in `test_preload.py` (the spec allows another read). Every
  command that writes now loads `jsonschema` (about 0.8 s) before its first write, whether it checks a value or not.
- Round 1: `preload.py` loads `jsonschema` by checking an empty object against an empty schema (`validate_psets`), not by
  `import jsonschema`: `test_cli_no_inline_schema_checks` refuses that line in any CLI source. The test is unchanged; no command
  runs a person's schema.
- Goal met, with little room: the three commands take 2.7 to 3.05 s, from 6.6 s. `tl_schema/validation.py` was outside the Allowed paths; the orchestrator read and applied that change (c0de43238).
- Step 4 (lazy typer tree, `defer_build`) not built: steps 1 to 3 reach the goal.
- `test_cli_sim_agent.py::test_tl_sim_is_wired_to_the_provider` names the group first: the hook is set when `sim` loads.
- Lazy imports the spec did not list: `tl_cli/{schema,proposal,thread_dispatch}.py`, documents `derivation/{mapping,schemas,validation}.py`.

## Blocked / question
No open question.
## Fix round 1
- F1 (fbf5ff15e): `tl_api.commands` registers the 348 command names with `tl_core.intent` when imported; the CLI had stopped
  importing it, so `--next <module command>:<key>` was refused on `record create|void`, `link add|retract`.
  `parse_intent_flags` imports it for a `--next command:target` item, before the ledger opens. Test in a new process: red, then green.
- Registrations compared, base bb26c4ae0 against head, after `tl --help`: the size of every module-level dict, set and list (and of those on `tl_*` objects) in modules both load, and an AST scan for top-level calls in the 96 modules head no longer loads at start. One difference, `tl_core.intent._REGISTERED` (348 to 0), and one such call, the same registration.
- F2: replaced by round 2.
## Fix round 2 (8d55209b5): one hook, no list of commands
- `tl_adapters/before_write.py`: `before_write(run)` and `run_before_write()`; both `write_tx` call it first, before a
  connection is taken. A function that raises stays pending; a second thread waits. The 167-command list is gone.
- `preload.py` keeps `validators()`; the root callback in `main.py` registers it. The API, MCP server and workers register
  nothing of their own; started through `tl` they load it once, before their first write. Reads use `read_tx` and never run it. `thread dispatch` still makes its runner before `open_uow`.
- Tests, new processes, no list: `pset set`, `record create`, `wf transition`, `qr revoke` hold `jsonschema` at the lock;
  signed-in `whoami` and `record show` end without it; `thread dispatch`, `proposal accept` as before.
  `tl-adapters/tests/test_before_write.py` on both databases: order, once, not for a read, again after a raise, two threads.
- Mutants, new tests only: call after the lock in SQLite, 8 failed; call after the lock in Postgres, 3 failed;
  registration dropped, 5 failed. All three red.
- F5 (re-check, orchestrator): a `linkml` that cannot be imported was caught as the package's fault, so `tl types sync` wrote a
  quarantine that outlived the repair. `validate_package` now calls `load_compiler()` before its `except`: the sync stops with the
  `ImportError` and appends nothing. Test for each of the three libraries, red without the call.
- Left: `compile_type` with registered types still imports 0.2 s of `linkml` under the lock (below the 0.7 s line of F2).
- Times, wall seconds (CPU within 0.01), median of 5, load 0.8 to 1.1, before is bb26c4ae0:

| | --help | whoami | techreg list | pset set |
|---|---|---|---|---|
| before CL1 | 6.68 | 6.94 | 6.85 | 6.47 |
| now | 2.77 | 2.71 | 2.93 | 3.90 |
## Times of round 1 (CPU seconds, median of 5, SQLite demo ledger P200, `TL_ENV=dev`, load 1.4 to 3.1; wall equals CPU)
`--help` / `whoami` / `techreg list` / terminal app / API, after each step:
before 6.53/6.94/6.99/7.61/6.15; 1 extypes 6.11/6.18/6.52/6.85/5.41; 2 sim 5.17/5.19/4.96/6.59/5.18;
3 `tl_api.commands` 3.87/4.01/4.33/6.77/5.36; documents derivation 3.82/3.80/3.94/6.72/5.45; `tl_schema` change 2.78/2.69/2.83. `whoami` has no session and exits 1 "not signed in". Terminal app: `make_app` on the ledger; API: `create_app`.
Also left on the start path: `fastapi` through `tl_cli/actors.py` -> `tl_api.auth` (0.18 s), `tl_lake` through `tl_cli/lake.py` (0.15 s).
## Behaviour
Help of all groups and commands plus 12 error and `--version` calls, with exit codes: 725 entries, before and after byte-identical. `build_router()` and the API are untouched. `sim` is a stand-in (`tl_cli/lazy_group.py`): naming it swaps in the real group before the root callback; walking `commands` loads it.

## Checks
- Round 2, after the last code change: `just check` pass (under the lock).
  `just gate packages/tl-adapters/tests` 394 passed; `just gate-pg packages/tl-adapters/tests` 470 passed;
  `just gate packages/tl-cli/tests` 1719 passed (57 min); each `gate: PASS`.
- Times after round 1, three runs, load 0.6 to 0.9: `--help` 2.68 to 2.86, `whoami` 2.75 to 3.05 (one run over 3 s),
  `techreg list` 2.81 to 2.99.
- Before round 1 (c07b490f7), `just gate` each PASS: tl-sim 427; tests/extypes + tests/tools 622; documents module 625;
  dev/tests 472; tl-cli 1709; tl-api 2563; tl-tui 2836 (2 skipped).
- Not run: tl-web, tl-mcp, the rest of tl-core and tests/; in round 2 also tl-api, tl-tui, tl-sim, which share `write_tx`
  and register nothing.
- Mutants on `test_start_imports.py`: eager `tl_sim` (sentinel) and eager `linkml` killed; walk of the unloaded group killed; no swap in `resolve_command` survived, test added (`--sim-dir`), then killed.
