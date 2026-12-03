# Operators: one registry for keys, palette, CLI, agent, scripts and replay

Status: design, not built. Contract: `web/src/ops/types.ts` (types only). Changes two decisions of `agent-mcp.md` (section 2 below). Answers findings 3 and 10 of `perf-modularity-review.md`. Used by `partitions.md` and `field-issues.md`.

## 1. What it is, and what is there today

An **operator** is a named command with a parameter schema, a typed result, a safety class and a lazy implementation. It is registered once and offered on every surface that suits it.

| Today | Count | Problem |
| --- | --- | --- |
| `registerAction` (`input/actions.ts`): id, label, keys, `run(app, ev)`, `enabled`, `hold`, `repeat` | 126 calls, about 115 fixed ids plus `preset.N`, `tool.<id>`, `topbar.mode.<id>` | No parameters, no result, no safety class, needs the viewer |
| `window.__xray*` globals | 62, about 115 calls into another feature | Untyped, order-dependent, block lazy loading |
| CLIs (`xray-classify`, `-config`, `-replay`, `-4d`, `-pack`, `-mcp`) | 6, each with its own argument parser and bundle | No shared way to run one viewer command on a file |
| MCP tools (`mcp/protocol.ts`) | 9, hand-written schemas | Every new ability is a protocol change |
| Ledger kinds | 27, closed list; replay knows each by name | A new feature means a new kind and a new replay branch |

## 2. Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Shape | `OpManifest` (data, `poll`, `load`) registered at install; `OpImpl` (`execute`, optional `invoke`) loaded on first run | The manifest costs nothing to import; this is the `load: () => import()` of finding 3 |
| Actions | `XrayAction` stays as the **key binding**. An action can point at an operator (`actionFromOp`): `enabled` is `poll`, `run` is `registry.run` with default params. Hold actions (navigation) and palette-only toggles do not become operators | `hold`, `repeat`, `modifiers` and key fall-through are input matters. Converting all 126 buys nothing; about 60 are view toggles nobody will call from a CLI |
| Safety | One `effect` (read, view, write, export, destructive) and a `needs` list, not three booleans | `needsViewer` is one of several needs; "destructive" alone does not cover "sends a picture out" |
| Undo | `undo: 'none' / 'stack' / 'own'`. No promise of general undo | The undo stack holds view poses and settings, 100 entries, no groups. `stack` means it already covers the change; `own` means the run returns its inverse |
| Poll | Needs are checked by the registry, then `poll(ctx)` gives null or one sentence. Headless, an operator with `viewer` in `needs` is refused before any code loads | The sentence is shown greyed in the palette, printed by the CLI, returned to the agent |
| Parameters | Plain JSON checked against a small JSON Schema subset by our own validator (about 150 lines, no dependency). Elements by GlobalId or by a criteria text, never by index. Files as `{ $file }` references resolved by the host | Indices change on reload; an agent must not name paths |
| Ledger | **Not** one entry per run. `ledger: 'never'` for read and view operators, `'run'` for one generic `op.run` event, `'domain'` when the implementation records its own existing kind | Zoom steps and view toggles would fill the 20,000-event cap in an afternoon; `classify.run` must not appear twice |
| Replay | `replay: 'rerun'` operators are run again by `xray-replay` with the recorded params and compared by a digest of their `facts`; others are counted as noted | One branch in `replay.ts` for all future operators |
| CLI | One new `xray` tool: `xray ops list`, `xray ops show <id>`, `xray run <id> --param k=v ... model.ifc --out DIR`. The six CLIs stay as they are in this build | They become aliases later, one at a time, each with its tests |
| MCP | Two gateway tools, `op_list` and `op_run`, plus the nine existing tools unchanged. Not one tool per operator | 40 generated tools cost every agent turn their schemas and make tool choice worse. A handful can be promoted to first-class tools later (`mcp` surface plus a list in `schemas.ts`) |
| MCP gating | read: free. view: needs `say`, paced like `script_run`. write: needs `say` and, for issues, still goes through proposals. export and destructive: the viewer asks the user on the agent chip, once per call; never headless | This reverses "no raw action runner" of `agent-mcp.md`. The reason for that rule (actions carry no safe/destructive flag) is what this design removes |
| Headless | The `xray` CLI is the headless host: model data, selection, issues and partitions without a viewer. `xray-mcp` still needs the page | This reverses "Headless mode: no" for the CLI only. An agent with a shell uses `xray run` |
| Scripts | A statement `run <op>(name = value, ...)`. Only operators with the `script` surface, which a manifest may list only when `effect` is read or view | A score can be scrubbed and is restored after a demonstration. A write in the middle of a timeline cannot be scrubbed back, and a shared script that deletes issues is a trap |
| Services | `app.services` (`provide`, `get`, `when`), typed by declaration merging on `ServiceMap`. Globals stay as aliases set in one place | `when` removes the install-order dependence; a feature adds its type without `ops/types.ts` importing it |
| Python, IfcOpenShell write-back, IDS | Later, as CLI-side operators behind `xray run`. No Pyodide | As proposed |

## 3. Run pipeline (`ops/registry.ts`, pure but for `load`)

1. Look up the id: `unknown_op`.
2. Fill defaults from the schema, validate: `bad_params` with the path of the first fault.
3. Needs: `model`, `selection` (not empty), `viewer`, `issues`, `partitions`, `geometry` against the context: `no_model`, `needs_viewer` or `poll_refused` with a fixed sentence per need.
4. `poll(ctx)`: `poll_refused` with its sentence.
5. Gate by `effect` and `via` (table below): `confirm_required` or `not_allowed`.
6. `ask` and `invoke` (viewer): the dialog; cancel gives `cancelled`.
7. `load()` (cached promise), `execute(ctx, params)` with the abort signal; a throw becomes `internal`, logged without the params.
8. Ledger by the `ledger` field; `undo: 'own'` pushes the returned inverse on the undo stack as one entry.

| effect | key, palette, ui | script | agent (MCP) | cli | replay |
| --- | --- | --- | --- | --- | --- |
| read | run | run | run | run | run |
| view | run | run | run with `say` | refused (`needs_viewer`) unless the operator is headless-capable (selection) | skip |
| write | run | not allowed | run with `say`; issues as proposals | run | rerun when `replay: 'rerun'` |
| export | run (the user chose it) | not allowed | user confirms on the chip | run, writes only under `--out` | noted |
| destructive | the operator's own confirmation | not allowed | user confirms on the chip | needs `--yes` | noted, never run |

Budget: registering 200 manifests under 2 ms; `poll` of all operators for one palette open under 1 ms (a test fails a poll over 0.05 ms on the sample model); validation under 0.1 ms for ordinary params, and a 2,000-entry GlobalId list under 2 ms. Params over 256 KB are refused.

## 4. Context

`OpContext` in the contract. Headless (`xray` CLI) it is built from the files on the command line with the loader `xray-replay` already uses (`ledger/nodeModels.ts`); in the viewer from the app.

| Port | Viewer | CLI |
| --- | --- | --- |
| `model` | the loaded model set | `extractIfc` + `buildMergedData`; no meshes kept unless an operator needs `geometry` |
| `selection` | live selection, as GlobalIds | starts from `--select "<criteria>"`, lives for the run; with `--out` the final set is written as `selection.json` |
| `issues` | the BCF controller's topics, `adoptTopics` | `--issues in.bcfzip` through `bcf/parse.ts` and `bcf/write.ts` (they import no DOM; the builder confirms this under Node first) |
| `partitions` | the store of `partitions.md` | computed on demand, stored file read from `--issues` or `--partitions` |
| `io` | file picker, dropped file, download | paths; writes only under `--out` |
| `viewer` | app, captions | null |

## 5. Surfaces

- **Keys and palette.** `actionFromOp(binding)` registers an `XrayAction`, so the keymap, the cheat sheet, rebinding, presets (`presets/engine.ts` calls `runAction`) and the palette work unchanged. The palette also lists operators with the `palette` surface that have no action, opens the dialog when the schema has a required parameter without a default, and shows the poll sentence for a greyed entry.
- **CLI.** `web/tools/xray.mjs`, bundled like the others (vite ssr on first use, into `tools/xray/`). `--param k=v` (the value is read as JSON when it parses, else as text), `--params FILE.json`, `--select`, `--issues`, `--out`, `--yes`, `--json`. A JSON result on standard output, progress on standard error. Exit: 0 done, 1 bad input, 2 refused by needs or poll, 3 failed. `xray ops list --json` prints `OpListEntry[]`.
- **MCP.** `op_list { text?, group? }` gives entries with the `mcp` surface (at most 50, with `refused` filled in); `op_run { id, params, say }`. Both are added to `ToolName`, `ToolArgs` and `ToolResults`; `isToolName` and the nine tools do not change, and `BRIDGE_PROTOCOL` stays `/1` (an older server never sends the new names). `OpErrorCode` values map onto `ErrorCode` (`bad_params` to `bad_args`, `confirm_required` to `consent_required`, the rest by name or `internal`). File parameters are refused over MCP.
- **Scripts.** `RunStmt ::= "run" Word ( "(" ( RunArg ( "," RunArg )* )? ")" )?` and `RunArg ::= Word "=" Expr`. The lexer needs nothing new: a dotted id is one Word, and `(`, `)`, `,`, `=` exist. `run` becomes a statement keyword. The compiler checks the id, the surface and the params (after evaluating the expressions) and reports faults as diagnostics on the line; the cue calls the registry with `via: 'script'`. A run cue has no duration and is not repeated on scrubbing backwards. It counts as one of `maxCues`.
- **Replay.** `replay.ts` gets one case for `op.run`; `ReplayHost` gets `runOp(record)`.

## 6. Privacy

Today's rules stay (`ledger/privacy.ts`, `agent-mcp.md` section 5); the registry enforces them in one place.

- A manifest whose schema has a property name matching `SECRET_NAME` is refused at registration (a test registers one and expects the refusal).
- No operator takes an author or a person as a parameter. The author comes from the configuration as today.
- `OpRunRecord.params`: canonical JSON; values of `x-private` properties dropped; a file reference becomes `{ sha256, bytes }` (no name, no path); a string over 200 characters becomes `{ chars, sha256 }`; a GlobalId list over 50 becomes `{ count, sha256 }`; then `scrub`.
- `facts` hold numbers, booleans and enum-like strings (checked: no spaces, at most 40 characters), so no title or name gets in.
- `via` is one of the fixed words. `agent` never names the client or the model.
- The console and MCP error texts never contain params. The MCP token and the bridge rules do not change.

## 7. What converts first

Twenty actions (ids kept, keys kept, each becomes an operator plus a binding):

| Group | Operators | effect | Headless |
| --- | --- | --- | --- |
| Selection (`input/commands.ts`) | `select.all`, `select.clear`, `select.invert`, `select.sameClass` | view | yes (selection port) |
| Visibility (`input/commands.ts`) | `visibility.hide`, `visibility.isolate`, `visibility.unhideAll` | view | no |
| Camera (`input/navigation.ts`) | `view.frameAll`, `view.frameSelection`, `view.projection` | view | no |
| Section (`plugins/section.ts`) | `section.fitSelection`, `section.clear` | view | no |
| Views (`plugins/views.ts`) | `views.save` (write), `views.next`, `views.prev` | write, view | no |
| Measure (`plugins/measure.ts`) | `measure.clear` | view, undo own | no |
| Issues (`plugins/bcf.ts`) | `bcf.create` (write), `bcf.export` (export), `bcf.clear` (destructive) | as named | export and clear: yes |
| Configuration (`plugins/configuration.ts`) | `config.reset` | destructive | no |

New operators with real parameters: `select.where { criteria, mode: replace/add/remove }`, `model.info {}`, `issues.import { file, source?, mapping?, tagProperties?, dryRun? }` (wraps the pure importer of `field-issues.md`; `dryRun` returns the plan counts; ledger `domain`: the importer records `issue.import`), `partition.compute { ...PartitionParams }` (write, ledger run, replay rerun), `partition.locate { globalId?, point?, tag? }` (read), `partition.rename { scheme, key, name }` (write; the name is `x-private`), and the pin view operators of `issues/pinOps.ts` (effect view; palette, script, mcp): `issues.pinsColour { by }`, `issues.pinsShow|pinsHide|pinsOnly { where }`, `issues.pinsReset {}`, `issues.filter { where }`. `where` is a query of the issue table (`field-issues.md` section 6); the pin rules are kept in `FieldState.rules`, evaluated in order, and touch the pins only.

Services first: `views`, `presets`, `issues` and `bcf`, `section`, `flythrough`, `script` (the six most-called globals, about 150 mentions in `src`). A ratchet test counts reads of another feature's `window.__xray*` in `src` and fails when the count goes up.

## 8. Modules and tests

Pure, in `web/src/ops/`: `schema.ts` (validate, defaults, canonical JSON), `registry.ts` (pipeline of section 3), `gate.ts` (the effect and via table), `record.ts` (params to `OpRunRecord`), `services.ts`, `cliArgs.ts` (argument parsing). Viewer: `viewerContext.ts`, `actionBridge.ts`, `paramDialog.ts` (form from a schema). Node: `headlessContext.ts`, `tools/xray.mjs`, `tools/xray/entry.ts`. Operators live with their feature as `<feature>/ops.ts` (manifests) and `<feature>/opsImpl.ts` (lazy).

Tests (`web/tests/ops-*.test.ts`): validator against the subset (every keyword, defaults, first-fault path); the gate table cell by cell; pipeline order with a fake operator (no `load` before poll passes; a throw gives `internal`); record scrubbing (private, file, long string, secret-named property refused); services (`when` resolves on a later `provide`); action bridge (existing keymap tests still pass with the 20 converted ids); CLI end to end on FZK-Haus (`ops list`, `run select.where`, `run model.info`, a viewer-only operator exits 2); replay of a ledger with `op.run`; the MCP gateway against the existing bridge tests; the grammar tests (`animscript-grammar-*.test.ts`) with the new statement.

## 9. Build

Three parallel pieces across this design and `partitions.md` (P1 and P2 are there), then serial joins.

| Piece | New files | Existing files it edits |
| --- | --- | --- |
| **P3 registry, services, CLI, first conversions** | `ops/*` of section 8, `tools/xray.mjs`, `tools/xray/entry.ts`, `input/ops.ts`, `plugins/*Ops.ts` for the groups of section 7, tests | `input/actions.ts` (adds `actionFromOp`, nothing removed), `input/commands.ts`, `input/navigation.ts`, `plugins/section.ts`, `views.ts`, `measure.ts`, `bcf.ts`, `configuration.ts`, `ui/palette.ts`, `app.ts` (`services` field and the alias table), `ledger/types.ts` (kind `op.run`), `ledger/replay.ts`, `ledger/host.ts`, `ledger/headlessHost.ts`, `package.json` (bin) |

P3 shares no file with P1 or P2. It touches `plugins/bcf.ts` and `ledger/types.ts`, which the field-issue builders may also touch: P3 keeps its edits there to added lines, and merges after them.

Join order: P1, P2, P3 in parallel. **J1** as in `partitions.md`. **J2** (after J1, P3, and both field-issue builders): the partition operators and `issues.import`, `IssueField.location`. **J3** (after P3, may run beside J2, disjoint files): MCP gateway (`mcp/protocol.ts`, `mcp/server/schemas.ts`, `mcp/server/mcp.ts`, `agent/dispatcher.ts`, `agent/host.ts`, `agent/chip.ts`) and the script statement (`anim/script/parser.ts`, `ast.ts`, `compiler.ts`, `scriptHelp.ts`, `docs-features/animation-script-grammar.md`). Then update `agent-mcp.md` section 1 with the two reversed decisions.

Not in this build: converting the other actions, retiring the six CLIs, the Python package, IfcOpenShell-side operators, an undo group for agent sessions.
