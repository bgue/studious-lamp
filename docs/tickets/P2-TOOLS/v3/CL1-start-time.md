# P2-TOOLS CL1: `tl` starts fast   kind: piece   review: full
Base: `p2/register`. Branch `p2/tools-cl1`, worktree `/home/user/wt/tools-cl1`. Implementer: `builder`. About 150 production lines.

## Measured 2026-12-25 (box at rest, SQLite)
`tl --help`, `tl whoami` and `tl techreg --help` each take 6.5 s, 6.3 s of it processor time; python alone 0.02 s. 2,933 modules are imported. By inclusive import time:
| What | s | Why it is loaded |
|---|---|---|
| `tl_api.commands` (`build_router()` at import: 348 request models) | 1.4 | `tl_cli.integration` -> `tl_sim.connector`; the CLI serves no route |
| `tl_core.extypes.compile` -> `linkml` 0.5, `jsonschema` 0.8 (of it `rfc3987_syntax` 0.76) | 1.3 | `tl_core.extypes.provider`, for every command |
| `tl_api.client` | 1.0 | the client |
| `tl_sim` (`client`, `mcp_caller` -> `mcp` 0.33) | 0.4 | the `sim` group |
| typer building 621 commands | 0.8 | the whole tree, for one command |

## Build, in this order; measure after each (median of 5, `tl --help`, `tl whoami`, `tl techreg list` on the demo ledger)
1. `tl_core/extypes`: `linkml` and `jsonschema` are imported where a package is compiled or validated, not at import. The same for any other user of `jsonschema`'s format
   extras on the start path.
2. The `sim` group and what `tl_cli.integration` takes from `tl_sim` load when used. `tl sim --help` and `tl --help` print the same text as before.
3. `tl_api.commands`: nothing on the CLI's start path imports it. `build_router()` still runs when the API app is made; the API, its OpenAPI document and its start-up checks
   do not change.
4. Only if 1 to 3 leave more than 3 s: a typer group that builds a sub-group when it is named (help texts of the groups at the top level stay). Then `defer_build` of
   pydantic models for the command classes, only with a proof that a broken model still fails in `just check` or a test, not at a user's first use.
Goal: 3 s or less for the three commands. Stop when it is reached. An idea that needs a rewrite of the client: report, do not build.

## Rules
- Behaviour does not change: the same commands, help texts, exit codes, error texts, `--json` output. Compare the help of every group before and after (a script; the result
  goes in the report).
- An error that shows today at start (a broken module, a package that does not load) still shows at start or in the command that needs it, with its text.
- Import inside a function carries one comment line with the reason (start time). `import-linter` contracts and `test_declared_deps` stay green.
- The terminal app (`tl-tui`) and the API share these modules: measure their start before and after too; neither gets slower.

## Test
`packages/tl-cli/tests/test_start_imports.py`: in a fresh process, after `tl --help` (and after `tl whoami` on a temp ledger), `sys.modules` holds none of `linkml`, `jsonschema`,
`rfc3987_syntax`, `mcp`, `tl_sim`, `tl_api.commands`. By module names, never by the clock. Each name is proved to bite (import it on purpose, see red).

## Allowed paths
`packages/tl-cli/src/**`, `packages/tl-core/src/tl_core/extypes/**`, `packages/tl-sim/src/**`, `packages/tl-api/src/tl_api/{commands.py,app.py,client/**}` (imports only),
module files only for a lazy import; their tests; `docs/reports/P2-TOOLS/CL1.md` (60 lines at most). Not the model or drawing viewers.
## Gates
`just check`; `just gate` of tl-cli, tl-sim, tl-core extypes tests, tl-api, tl-tui (separate runs); `just gate dev/tests`. Mutant: one eager import put back.

## Fix round 1 (review at e4aa945e0)
- **F1 HI, a registration is lost.** `tl_api/commands.py:319` calls `register_command_names` at import. The `tl` process no longer imports it, so `tl_core.intent` knows 0 of the
  348 names and `tl record create --next EditRecord:REC-1` is refused ("intent next names a command that does not exist"); before, it was created. Also `record void`, `link add`,
  `link retract`. Fix: when `parse_intent_flags` (`tl_cli/intent_flags.py`) is given a `--next command:target` item, import `tl_api.commands` there (one comment line: start time,
  and that the import registers the names). The callers parse before they open the ledger; keep that. No import for `text:` items, `--why`, `--toward`, `--goal-ref`.
  Test in a FRESH process (a subprocess; in one process another test hides the fault): `record create --next EditRecord:<key>` and `link add --next ...` succeed; a made-up command
  name is still refused with the same text. Shown red without the fix.
- **F2 MD, slow imports under the ledger's write lock.** An import of 0.7 s or more must not run after `open_uow`. `thread_dispatch.py`: bind the runner before `open_uow`.
  `pset.py` `set`: load `jsonschema` before `open_uow`. Then list every `tl` command that writes and reaches `validate_psets`, `body_issues`, `compile_type`, the documents
  derivation or `tl_api.commands` for the first time inside an open unit of work (start with techreg `values.py`, `extypes/service.py`, `extypes/body.py`, `record create|edit`) and
  give each the same one-line treatment through ONE small helper in `tl_cli` (say `tl_cli/preload.py`), called before the ledger opens. The API and the workers load once per
  process: leave them.
  Test, fresh process: a table of those commands; at the first `BEGIN IMMEDIATE` (or the first `open_uow`) `jsonschema` is already in `sys.modules` for each; a read-only command
  (`tl whoami`) still loads none.
- **F3 LO** report: state the registration effect and how all import-time registrations were compared, base against head. Remove the two stale lines about `jsonschema`
  (the change is applied and tested); 60 lines at most.
- **F4 LO** commit messages say what and why in a body.
- Trap: threads that first import `linkml` through different submodules can deadlock (rdflib). `compile_type` enters by `linkml_runtime.utils.schemaview`; a preload uses the same entry.
Start time stays 3 s or less for the three commands. Gates: `just check` under the lock; `just gate` of tl-cli (whole); the techreg CLI tests you touch.

## Fix round 2 (orchestrator, at 4dd6be176): one hook, no list of commands
F1 is accepted. F2 works, but by a list of 167 commands (and its copy in the test) that every new module must remember; a command left out is slow under the lock and nothing says so.
Every write transaction on both databases starts in `write_tx` (`tl_adapters/{sqlite,postgres}/engine.py`); reads, the session check included, use `read_tx`. So:
1. `tl_adapters/before_write.py`: `before_write(run)` registers a function of the process; `run_before_write()` calls each once in the life of the process, thread-safe; a function that
   raises is not marked done and its error reaches the caller. No import of `tl_schema` or `tl_cli` there. Both `write_tx` call `run_before_write()` first, before a connection is
   taken from the pool (Postgres: before `BEGIN`, so no transaction waits for the import). Nothing registered: no work.
2. `tl_cli/preload.py` keeps `validators()` only; `main.py` registers it at the root callback. `_VERBS`, `paths`, `_before`, `install` go. Registering twice in one process (CliRunner)
   runs it once. The API, the MCP server and the workers register nothing.
3. `tests/test_preload.py`: no list. Fresh process: `pset set`, `record create`, `wf transition` and one module command take the lock with `jsonschema` loaded; `whoami` (signed in, on
   a temp ledger) and `techreg list` or another read end without it; `thread dispatch` and `proposal accept` as now. In `tl-adapters` tests, both databases: the function runs before the
   first statement of the first write transaction, once, not for a read, and again after it raised; two threads that write at the same time run it once and neither starts early.
4. Mutants: the call after the lock in SQLite, the same in Postgres, the registration dropped: each red.
5. Report: round 2 replaces the F2 lines of round 1; times again (add `pset set`, before CL1 against now). 60 lines at most.
Allowed paths, added: `packages/tl-adapters/src/tl_adapters/{before_write.py,sqlite/engine.py,postgres/engine.py}`, `packages/tl-adapters/tests/**`.
Gates: `just check` under the lock; `just gate packages/tl-cli/tests`; `just gate packages/tl-adapters/tests`; `just gate-pg packages/tl-adapters/tests` (cluster at localhost:5432).
