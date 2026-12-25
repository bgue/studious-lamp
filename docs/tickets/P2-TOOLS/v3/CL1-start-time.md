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
