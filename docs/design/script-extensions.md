# Animation script: extensions, new element sets, look, zones, film — design review and spec

Repo read: `/home/user/xray-ref/web` (read-only). Paths below are relative to `web/` unless they start with `tools/` or `models/` at the repo root.
Nothing in this spec has been built or run; counts quoted from the sample models were taken with `grep` on the IFC text.

## 0. Findings in the code that shape the design

| # | Finding | Where | Consequence |
|---|---|---|---|
| F1 | `compileScript` is synchronous and pure. Element refs stay refs in the score; only loops, `the count of`, `there are` call `opts.resolve` at compile time. | `src/anim/script/compiler.ts` (`idsOf`, `forEach`, `ref`) | Clash, revision and scan results are async or heavy. They need an **async prepare step before the sync compile**. `run op(...)` cannot feed them: an op cue fires at play time, after all control flow is already decided. |
| F2 | A `Word` token may contain dots (`Pset_X.Prop`, `model.info`). | `lexer.ts`, grammar §1 | `fourd.late`, `clash.count` are one token. Qualified names cost nothing in the lexer. |
| F3 | A criteria operand with no comparison is tested for TRUE; partition columns are already attached to the model table at run time. | grammar §8 `QPrimary`; `src/query/table.ts` `setModelPartitions`, `PARTITION_COLUMNS` | Static sets can be **boolean virtual columns** (`where class = IfcWall and revision.new`). Boolean algebra comes free, and the Sets tab and search bar get them too. |
| F4 | `revision.compare` has effect `write`: in the viewer it goes through `controller.startFromFile`, which stores a snapshot and a session in IndexedDB. The pure part is `snapshotOf` + `diffModels`, already used headless. | `src/ops/reviewOps.ts:52`, `src/revision/opsImpl.ts` `headlessDiff` | "Compare without storing" is a new read-only path over `diffModels`, not a flag on the existing operator. |
| F5 | The loader keeps ports only as undirected element pairs `relations.ports: [a, b][]`. Port `FlowDirection` is dropped. | `src/model/ifcRaw.ts:843-866`, `src/types.ts:71` | `connected to` works today. `upstream of` / `downstream of` need a loader change. |
| F6 | **No model in `models/` has a single `IfcDistributionPort` or `IfcRelConnectsPorts`** (Process-Plant: 0 ports, 18 `IfcDistributionSystem`, 407 pipe segments, 81 valves, 11 pumps). | `grep` on `models/*.ifc` | Connectivity on the plant model must be inferred from touching ends, and direction must come from the script. Port-based code can only be tested on a fixture. |
| F7 | Point-cloud deviation is per point (`DistanceFn` returns a distance only). | `src/pointcloud/deviation.ts` | `scan deviation > N` per element needs point-to-element attribution, which does not exist yet. |
| F8 | `ElementState` already has `future`, `behind`, `ahead`; the schedule runner's sets are `active`, `completed`, `critical`, `future`. | `src/schedule/types.ts:358`, `src/anim/fourd/runner.ts:43` | `late`, `ahead`, `not started` as live sets are a small runner change. |
| F9 | Per-element alpha and tint exist in the 4D sink (`setAlpha`, `setTint`). No saturation channel. | `src/anim/fourd/viewerSink.ts:96,115` | Ghost = alpha, highlight = tint plus emphasis; desaturate needs a new channel. |
| F10 | `xray-4d render` already drives the viewer through Playwright and writes mp4/webm/png zip, with `--param` and `--use-dir`. Captions are composited into frames by the HUD layer. | `tools/xray-4d/commands.mjs` `doRender`, `src/anim/record/session.ts` | `xray film` is that driver without the plan requirement, plus stills and sidecars. |
| F11 | Parser and compiler are two 1 650-line files, each one large `switch`. Unknown first word + a `use` line = library handler call. Handlers may not take a `RESERVED` name. | `parser.ts:1485`, `compiler.ts:75` | Parallel work is impossible until there is a registration seam. New words must not join `RESERVED`, or old scripts with a handler called `highlight` break. |
| F12 | A parse error ends compilation (`compileProgram` returns early). A bad `repeat for each` header throws before `loopBody`, so the body is read at the outer level and `end repeat` reports a second error. | `compiler.ts:1627`, `parser.ts:1396-1460` | Recovery work is needed for the "one error, one message" goal. |

---

## A. Verdict and design

### A.1 Verdict

**Agree with the architecture, disagree with the mandatory declaration, and move the boundary in one place.**

1. **Small core + extensions: yes, as the internal architecture.** Every extension owns its words, sets, collections, fields, diagnostics, help and grammar fragment in its own folder. This is also the only way the work can be split (F11).
2. **A declaration line that must be present: no.** Reasons:
   - `schedule`, `at`, `repeat for each issue`, `walk to issue` already work with no declaration. They can never require one. A mandatory line would create two classes of extension for ever.
   - With a mandatory line, the most frequent error in the language becomes "you forgot the line". The language is for people who are not programmers.
   - The registry knows every word of every extension, so the compiler can turn an extension on at first use and still give the "this belongs to the clash extension" message.
   - The backward-compatibility worry (a new word changes an old script) is solved more safely by **soft keywords** (A.5) than by a gate.
   
   So: **extensions turn on at first use. `use <extension> ...` is optional and exists to give options** (the earlier model, the plan, a tolerance) and to break a tie.
3. **Run-time ambiguity rules: keep them minimal.** All eight extensions are first-party. A test fails the build when two extensions export the same short name for the same position. The qualified form stays as the escape hatch and for future third-party extensions.
4. **Boundary change: sets are columns.** The starting position has each extension owning "element sets". Better: an extension contributes **virtual query columns**; a set word (`late`, `new`, `clashing`) is sugar for a boolean column. This puts set algebra where the language already has it (the criteria), instead of inventing `and` / `or` between element expressions.
5. **Generic loop: yes**, and the core registers its own collections (`elements`, `sets`, `storeys`) through the same API so there is one code path.
6. **One thing to add to the starting position: the prepare step (F1).** Without it, clash, revision and scan cannot be compile-time sets at all.

### A.2 Core vs extension

| Layer | Contents |
|---|---|
| **Core** (always there) | Values, expressions, `put`, `if`, all `repeat` forms incl. the generic collection loop, handlers, functions, `param`, `use`. Timing: `wait`, `together`. Camera: `fly`, `orbit`. Visibility: `show`, `hide`, `isolate`, `select`, `focus`, `section box`, `explode`, `collapse`. Look: `set`, `mode`, `apply preset`, `tint` (plain and `by`), **`ghost`, `desaturate`, `highlight`, `clear look`, `legend`**. Notes: `caption`, `label`, `hover`, `log`. Operators: `run`, `export`. Element forms: `where`, `class`, `set`, `the selection`, `everything [except ...]`, `it`, `elements`, **`within N m of`**. Collections: `elements`, `sets`, **`storeys`**, text chunks. |
| `fourd` (implicit, legacy) | `schedule`, `at`. Sets `active`, `completed`, `critical`, **`late`, `ahead`, `not started`**. Columns `fourd.*`. Collection `activities`. |
| `issues` (implicit, legacy) | Issue-round statements, collection `issues`, `speed up`, `cut levels`, `show/hide issues`. |
| `clash` | Collection `clashes`; set `clashes` / `clashing`; relation `clashing with`; columns `clash.*`. |
| `revision` | Sets `new`, `changed`, `deleted`; collection `changes`; columns `revision.*`. |
| `scan` | Set `scan deviation <op> N unit`; columns `scan.*`. |
| `plant` | Relations `connected to`, `upstream of`, `downstream of`; collection `systems`; columns `plant.*`. |
| `zones` | `zone`, `route`, `remove zone`; relation `inside zone`. |
| `film` | `subtitle`, `chapter`, operator alias `picture` (`export picture(name = ...)`). |

`within N m of` is core, not an extension: it needs only element bounds, and it is useful with every other set.

`fourd` and `issues` are **declared** through the registry in this increment (words, help, grammar, diagnostics) but their parser and compiler code **stays where it is**. Moving 600 lines out of the two monoliths is a refactor with no user value and a real regression risk; defer it.

### A.3 Declaration syntax

```
use "Floor helpers"                          -- unchanged: a saved script (a String)
use clash                                    -- optional: an extension (a Word)
use clash check penetration, clearance
use revision "Plant rev B.ifc"
use fourd plan "Tower A"
use scan tolerance 20 mm
use plant flow from elements "2O2Fr$t4X7Zf8NOew3FLOH"
```

- `use` + **String** = library, exactly as today. `use` + **Word** = extension. The token type decides; there is no clash.
- Top level only (as today). Order does not matter: all `use` lines are read before anything is compiled. The same extension twice with different options is an error.
- Options are per extension, each a keyword and a value; unknown option = error with the extension's usage line.
- Cross-confusion is diagnosed both ways (catalogue B.4 #3, #4).

### A.4 Name resolution

Short names are what people write; `<ns>.<name>` is always accepted in the same place.

| Position | Lookup order |
|---|---|
| First word of a line | 1. core statement words (today's `STATEMENT_WORDS`). 2. the script's own and library handlers. 3. soft core words (`ghost`, `desaturate`, `highlight`, `legend`, `clear`) and extension statement words. 4. with a library `use` line: a library call (today's rule). 5. error. |
| Element position | 1. today's forms. 2. set words and collection plurals of extensions. 3. relation words (two-word lookahead, A.6). |
| Column in a criteria | Today's order unchanged (core, exact property key, key ignoring case, facet shortcuts, bare property name), **then** qualified extension column, **then** short extension column. A name that fits nothing still reads as NULL. |
| `the <field> of <x>` | By what `<x>` is: an element → core facts, then extension columns; a row of a collection → that collection's fields. |
| `in <collection>` | Collection plurals, short or qualified. |

Rules:

- **Handlers win over new words (step 2 before 3).** A script that defines `on highlight` keeps calling its handler and gets one warning. Nothing new joins `RESERVED`.
- **Extension columns come last in the criteria.** No existing query changes meaning.
- **Ambiguity:** if two extensions offer the same short name in the same position, the one named by a `use` line wins; with none or both named it is an error that lists the qualified forms. A unit test (`ext-registry.test.ts`) asserts that the shipped extensions never collide, so this path is for the future.
- **Typos in a namespace:** a dotted column whose prefix is within edit distance 1 of an extension name, and which is not a property key of the model, gets a warning with a did-you-mean (it would otherwise silently read as NULL).
- **Turned on at first use.** An extension can be *unavailable* in a host (no model, no cloud, no earlier model); that is the error, reported once per extension per script.

### A.5 Backward compatibility

- Every existing form parses to the same tree and compiles to the same cues. Old forms are sugar:

| Old form | Is now |
|---|---|
| `repeat for each element in <elements>` | generic loop over collection `elements` with an element source |
| `repeat for each set in sets` | generic loop over core collection `sets` |
| `repeat for each issue [in issues] [where "..."] [in order of ...]` | generic loop over `issues.issues`, whose filter language is declared as `text` |
| `active`, `completed`, `critical` | `fourd` live sets |
| `tint <elements> <colour>` | unchanged; `tint ... by` is a new alternative after the elements |

- New first words are **soft**: not in `RESERVED`, shadowed by a handler of the same name, still usable as variable names (the precedent is `fade`).
- New words that end a criteria (`within`, `connected`, `upstream`, `downstream`, `inside`, `clashing`, `except`) end it **only** with their partner word next and when no value is due (A.6). `where connected = true` keeps reading `connected` as a column.
- Score: new cue kinds and `ElementRef` variants only (the file's own "additive only" contract). A player that does not know a cue kind skips it.
- `ScriptDiagnostic` gains optional fields only; `formatDiagnostic` output for existing errors is byte-identical.
- Gate: a golden test compiles every `xrayanim` block of the three doc pages and every entry of `examples.ts` and compares the Score JSON with goldens **recorded from the commit before the kernel**.

### A.6 Element expressions

```
<base> <relation> <relation> ...        -- the base, narrowed by each relation in turn (intersection, left to right)
<relation>                              -- no base: everything, narrowed
```

- Base: today's forms, plus `everything except <elements>`, set words (`late`, `new`, `changed`, `deleted`, `clashes`, `clashing`, `scan deviation > 20 mm`), and `( <elements> )`.
- Relations: `within N m of X`, `near X within N m` (alias), `connected to X`, `upstream of X`, `downstream of X`, `clashing with X`, `inside zone "Name"`.
- The `X` of a relation is a base (no relation of its own unless in parentheses). So `class IfcValve downstream of set "Feed" within 5 m of set "Pumps"` is valves ∩ downstream(Feed) ∩ near(Pumps).
- A relation word ends a `where` criteria at depth 0 only when (a) its partner follows (`within` + a number, `connected` + `to`, `upstream`/`downstream` + `of`, `inside` + `zone`, `clashing` + `with`, `except` after `everything` only, `near` + an element start) and (b) no value is due — the same test the tint colour already uses.
- Static sets inside a criteria need no new syntax: `where class = IfcWall and revision.new`, `where fourd.percent < 50 and not fourd.critical`, `where clash.count > 0`.
- Distances carry a unit, always: `m`, `cm`, `mm` (also `metre(s)`, `meter(s)`), glued or separate (`2m`, `20 mm`). A bare number is an error, because 20 could be millimetres or metres.

### A.7 The generic loop

```
repeat for each <item> [<name>] in <source> [where <filter>] [in order of <order> [descending]]
```

- `<item>` is the singular of a collection; `<source>` is its plural, or for `element` an element expression.
- `it` is the row. `index` counts from 1. An optional `<name>` holds the row too, so an outer row is reachable inside a nested loop.
- In an element position, `it` is the row's elements (a clash: both; a change: the head element; an activity or system: its members). `the <field> of it` reads a field of the row.
- `where`: for collections with fields, the criteria grammar over the collection's fields (`where priority = "High" and gap < 0`). For `issues` it stays the quoted Issues-filter text.
- `in order of`: a named order of the collection (`nearest`, `route`, ...) or any field, with `descending`.
- Element loops gain `in order of <column>` (for example `in order of elevation`).
- Cap: 500 rows, as today. Message says how to narrow.

Collections and fields:

| Collection (item) | Owner | Fields | Named orders | `it` as elements |
|---|---|---|---|---|
| `elements` (element) | core | every column | any column | itself |
| `sets` (set) | core | `name`, `count` | `name` | members |
| `storeys` (storey) | core | `name`, `elevation`, `count` | `elevation` (default), `name` | members |
| `issues` (issue) | issues | `title`, `status`, `number`, `priority`, `level` (today's) | `number`, `nearest`, `priority`, `route` | — |
| `clashes` (clash) | clash | `title`, `check`, `severity` (number), `priority` (High/Normal/Low), `status` (opening/no opening/unknown), `gap` (mm), `storey`, `first`, `second` (GlobalIds), `x`, `y`, `z` | `severity` (default, worst first), `nearest`, `route`, `storey` | first and second |
| `changes` (change) | revision | `category` (new/changed/deleted/rematched), `flags` (comma list), `move` (m), `class`, `name`, `storey`, `element` (GlobalId; of the base for deleted) | `category` (default), `storey`, `class` | head element (deleted: the ghost) |
| `activities` (activity) | fourd | `code`, `name`, `percent`, `plannedStart`, `plannedFinish`, `actualStart`, `actualFinish`, `status`, `critical`, `float` | `plannedStart` (default) | linked elements |
| `systems` (system) | plant | `name`, `count` | `name` | members |

Dates are text `YYYY-MM-DD`; the existing natural-order text comparison orders them correctly.

### A.8 Compile-time model

**Two steps.** `prepareScript(program, host)` is async and runs once per Run, per CLI render, and on demand from the editor. `compileScript` stays sync and pure and reads what prepare produced through `opts.ext[ns]`.

```
parse → collect needs (use lines, words, qualified columns) → prepare (async, per extension, cached) → compile (sync) → score
```

- Cache key: extension, its options, the model identity. Editing the script text does not recompute a clash run.
- **Editor check without data:** the extension reports `pending`. The compiler gives one `info` diagnostic ("worked out when the script runs"), runs dependent loops zero times, and does not report follow-on errors. Run always prepares first.
- Cheap sources (plant graph, bounds index, plan data) prepare synchronously inside the editor check.

| Set / feature | When resolved | How | Notes |
|---|---|---|---|
| `clashes`, `clashing`, `clashing with`, `clash.*` | compile (prepared) | `runPenetrations` + `penetrationResults`; `clearance` check when asked. Rows keyed `clash:<clashKey>`. | Snapshot. Refs are emitted as GlobalId lists. |
| `new`, `changed`, `changes`, `revision.*` | compile (prepared) | new read-only service `revision.diff(file)`: `snapshotOf` ×2 + `diffModels`, in memory only. New operator `revision.diff` (effect `read`, surfaces script, cli, mcp). | Nothing is written to the revision store or the ledger. In the viewer the earlier model is a stored snapshot by name, else a file picker during prepare; on the CLI `--earlier`. |
| `deleted` | compile (prepared), drawn by a ghost cue | base meshes through `revision/ghost.ts` | Not in the head model. Allowed: `show`, `fly to`, `highlight`, count, list, loop. Refused with its own message: `hide`, `isolate`, `tint by`, `label`. |
| `active`, `completed`, `critical`, `late`, `ahead`, `not started` (bare) | **run time** | `ElementRef {schedule: ...}`; add `behind`, `ahead` to the runner's sets (`future` exists) | Live while a schedule plays. Cannot be counted or looped (today's rule; the plan may be rebuilt by the host with view/from/to). |
| the same with `at date "D"` [`of plan "P"`] | compile | element state at plan time D from the plan's timelines | Countable and loopable. Default plan: the one of `use fourd plan`, else the only loaded plan. |
| `fourd.*` columns | compile and play start | attached to the model table like the partition columns; static plan data as of the data date | Plan chosen by `use fourd plan`, else the only plan; several plans and no choice = error. |
| `scan deviation`, `scan.*` | compile (prepared, async) | deviation run with point-to-element attribution (new), aggregated per element: p95, max, mean, points | Needs an open cloud. `scan.deviation` is the p95 in metres. |
| `within N m of X` | compile | bounds-to-bounds distance (`issues/clash.ts` `closestPoints`) over a bounds index | X must be resolvable at compile time (not a live schedule set). `the selection` is frozen at compile, with a warning. |
| `connected to`, `upstream of`, `downstream of`, `systems`, `plant.*` | compile | graph from `relations.ports`; fallback: touching ends of distribution elements within a tolerance (default 20 mm), same system when systems exist | Direction: from port `FlowDirection` when the loader keeps it (new `relations.flow`), else from `use plant flow from <elements>` (edges point away from the source by breadth-first distance). No direction = error for upstream/downstream; `connected to` still works. |
| `tint ... by` | compile | values read per element, bucketed, one plain `tint` cue per bucket | No new cue kind. At most 12 categories (the rest grey) or 2–9 numeric steps (default 5). |
| `legend` | compile | entries from the last `tint ... by`, or listed by hand; one `legend` cue | Drawn by the HUD, so it is in the video. |
| `ghost`, `desaturate`, `highlight`, `clear look` | run time | new `look` cue with an `ElementRef` | Ghost alpha multiplies the visibility fade alpha; it does not replace it. |
| `zone`, `route`, `remove zone` | run time | `zone` / `zoneRemove` cues; anchor is an `ElementRef` or a point | Geometry is built when the cue starts. |
| `inside zone "N"` | compile | anchor resolved at compile; element bounds centre against the shape | Anchor must be compile-resolvable. |
| `subtitle`, `chapter` | run time | `subtitle` and `chapter` cues | Recording collects them into sidecar files. |
| `export picture(...)` | run time | `op` cue for `film.picture`, `export: true` | In a frame-stepped recording it saves the composed frame; in live play it downloads a PNG. |

### A.9 Extension registration API

New folder `src/anim/script/ext/`. Types in `ext/types.ts`; the registry in `ext/registry.ts`; one folder per extension.

```ts
// src/anim/script/ext/types.ts
export interface ScriptExtension {
  /** Namespace: lower case, one word. Also the word after `use`. */
  ns: string;
  title: string;                       // "Clashes"
  summary: string;                     // one line, for help and the "belongs to" hint
  /** fourd, issues: on in every script, no mention needed. */
  implicit?: boolean;
  /** Options of the `use <ns> ...` line. */
  options?: UseOptionDef[];
  statements?: StatementDef[];
  sets?: SetDef[];
  relations?: RelationDef[];
  collections?: CollectionDef[];
  columns?: ColumnDef[];
  /** Short operator names: `picture` -> `film.picture`. */
  opAliases?: Record<string, string>;
  /** Every message this extension can give. Keys are the stable codes. */
  diagnostics: Record<string, DiagnosticTemplate>;
  help: StatementHelp[];               // group is the extension title
  examples?: Array<{ name: string; text: string; model?: string }>;
  grammar: { ebnf: string; keywords: string[]; notes?: string[] };
  /** What the compiler needs before it runs. Absent: nothing to prepare. */
  prepare?(need: ExtNeed, host: ExtHost): Promise<ExtData | Unavailable> | ExtData | Unavailable;
}

export interface StatementDef<T = unknown> {
  word: string;                        // first word; `<ns>.<word>` is accepted too
  kind: string;                        // tree kind, `<ns>.<name>`; listed in the grammar-structure test
  usage: string;
  /** May stand in a function body? Default false. */
  pure?: boolean;
  parse(p: ParseCtx): T;               // throws p.fail(...)
  compile(node: T, c: CompileCtx, t: number): number;   // returns the time after the statement
}

export interface SetDef {
  words: string[];                     // ['not', 'started'] or ['late']
  /** column: sugar for a boolean column. live: a run-time ElementRef. custom: own parse and resolve. */
  how: { column: string } | { live: ElementRef } | { parse(p: ParseCtx): unknown; resolve(node: unknown, c: CompileCtx): string[] };
  /** Statement kinds that may not take this set, with the message code (deleted + hide). */
  refuse?: Record<string, string>;
}

export interface RelationDef {
  words: [string, string?];            // ['downstream', 'of'], ['within']
  parse(p: ParseCtx): unknown;         // after the words; reads its own base with p.elementBase()
  resolve(node: unknown, c: CompileCtx): Set<string> | ((gid: string) => boolean);
}

export interface CollectionDef<Row = unknown> {
  item: string; plural: string;        // 'clash', 'clashes'
  fields: FieldDef<Row>[];
  filter: 'criteria' | 'text';
  orders: Record<string, (rows: Row[], c: CompileCtx) => Row[]>;
  defaultOrder: string;
  rows(c: CompileCtx): Row[] | Pending;
  key(row: Row): string;               // `<ns>:<id>`
  elements?(row: Row): string[];
  label(row: Row): string;             // for messages and `log`
}

export interface FieldDef<Row> { name: string; kind: 'text' | 'number' | 'yesno' | 'date' | 'element'; describe: string; get(row: Row): string | number | boolean | null }

export interface ColumnDef {
  name: string;                        // 'percent' -> `fourd.percent`
  kind: 'text' | 'number' | 'yesno' | 'date';
  describe: string;
  /** Short name allowed in criteria and facts? Default true. */
  short?: boolean;
  get(globalId: string, data: ExtData): string | number | boolean | null;
}

export interface DiagnosticTemplate {
  severity: 'error' | 'warning' | 'info';
  /** `{name}` placeholders. */
  message: string;
  hint?: string;
  fix?: string;                        // text of the fix; the edit itself is built at the call site
}
```

`ParseCtx` and `CompileCtx` are narrow facades, so an extension never imports `parser.ts` or `compiler.ts`:

```ts
export interface ParseCtx {
  cursor: Cursor;                                   // peek, next, eatWord, eatPunct, atEnd
  elements(opts?: { trailing?: 'colour' | 'off' }): Elements;
  elementBase(): Elements;
  expr(): Num; full(): Num; str(what: string): Str; length(): Length; quantity(): Num;
  options<K extends OptionKey>(allowed: K[]): Options;
  end(hintWords: string[], usage: string): void;
  fail(code: string, args?: Record<string, string | number>, at?: Tok | Span): ScriptError;
}
export interface CompileCtx {
  num(n: Num): number; text(s: Str): string; value(n: Num): string | number | boolean;
  secs(n: Num | undefined, fallback: number, what: string): number;
  metres(l: Length): number;
  ref(e: Elements): ElementRef; ids(e: Elements, why: string): string[];
  data<T extends ExtData>(ns: string): T | Pending;
  emit(cue: Cue, at: Span): void;
  err(code: string, at: Span, args?: Record<string, string | number>): ScriptError;
  warn(code: string, at: Span, args?: Record<string, string | number>): void;
  now(): { running: Running | null; t: number };
}
```

Host side (the viewer and the CLI page), also per extension so pieces do not share files:

```ts
// src/anim/script/ext/host.ts
export interface ExtHost { model: ModelPort | null; services: ServiceRegistry; io: IoPort; params: Record<string, ParamValue>; signal: AbortSignal; progress(done: number, total: number, what: string): void }
export function registerExtension(ext: ScriptExtension): () => void;
export function registerCueRunner(kind: CueKind, runner: CueRunner): () => void;        // viewerHost dispatches unknown kinds here
export function registerColumns(model: SceneModel, ns: string, cols: ColumnDef[], data: ExtData): void;   // into query/table.ts
```

What reads the registry: the parser (first-word, element, relation and collection tables), the compiler, `scriptHelp.ts` (help and groups), `highlight.ts` (keyword colouring), `examples.ts`, the docs tests, `tools/skill-check`.

Tree and score additions (the only changes to shared type files, all made by the kernel piece):

```ts
// ast.ts
| (Base & { kind: 'ext'; ext: string; stmt: string; node: unknown })
| (Base & { kind: 'forEachIn'; item: string; collection: string; name?: string; source?: Elements; where?: Elements | Str; order?: { by: string; desc?: boolean }; body: Stmt[] })
| (Base & { kind: 'useExt'; ext: string; extSpan: Span; options: Array<{ name: string; nameSpan: Span; value: unknown }> })
| (Base & { kind: 'look'; op: 'ghost' | 'desaturate' | 'highlight' | 'clear'; target: Elements | null; amount?: Num; off?: boolean; colour?: Text; fading?: Num; for?: Num })
| (Base & { kind: 'legend'; off?: boolean; title?: Str; entries?: Array<{ colour: Text; label: Str }>; for?: Num })
// tint gains: by?: { field: string; fieldSpan: Span; ramp?: Text; reversed?: boolean; colours?: Text[]; from?: Num; to?: Num; steps?: Num; as?: 'categories' | 'numbers' }
// Elements gains: { k: 'ext'; ext; set; node } | { k: 'except'; of: Elements } | { k: 'narrow'; base: Elements | null; relations: Array<{ ext; rel; node } & Span> }

// score.ts (additive)
ElementRef |= { allExcept: ElementRef } | { schedule: 'behind' | 'ahead' } | { ghosts: string[] }   // ghosts: base GlobalIds of deleted elements
Cue |= { kind: 'look'; elements: ElementRef | null; ghost?: number | null; saturation?: number | null; highlight?: string | null; clear?: true }
     | { kind: 'legend'; title?: string; entries: Array<{ colour: string; label: string }> | null }
     | { kind: 'zone'; name: string; shape: ZoneShape; anchor: ElementRef | { point: V3 }; colour?: string; height?: number }
     | { kind: 'zoneRemove'; name: string | null }
     | { kind: 'subtitle'; text: string }
     | { kind: 'chapter'; title: string }
```

### A.10 The new statements in one place

| Statement | Lasts | Default |
|---|---|---|
| `ghost <elements> [by N percent] [fading over N]` / `ghost <elements> off` | fading time | 85 percent, instant |
| `desaturate <elements> [by N percent] [fading over N]` / `... off` | fading time | 100 percent, instant |
| `highlight <elements> [<colour>] [fading over N] [for N]` / `... off` | `for N` when given (then it clears itself), else fading time | yellow, instant, stays |
| `clear look [of <elements>] [fading over N]` | fading time | everything; removes ghost, desaturate, highlight and tint |
| `tint <elements> by <field> [ramp <name> [reversed]] [colours c, c, ...] [from A to B] [steps N] [as categories\|numbers] [fading over N]` | fading time | text → palette `safe` (Okabe–Ito, 8 colours); numbers → ramp `viridis`, 5 steps, the range of the data |
| `legend ["Title"] [with <colour> "label", ...] [for N]` / `legend off` | nothing (does not wait) | entries of the last `tint ... by`; stays until `legend off` |
| `zone "Name" radius N m [height N m] [colour c] around <elements>\|point x, y[, z] [fading over N]` | fading time | height 0.2 m (a disc), colour red, instant |
| `zone "Name" swing N m [from A to B degrees] [inner N m] [height N m] [colour c] around ...` | fading time | full circle |
| `route "Name" [width N m] [colour c] through <stop> then <stop> ...` | fading time | width 1 m; a stop is elements (their centre) or a point |
| `remove zone "Name" [fading over N]`, `remove zones` | fading time | |
| `subtitle "text" [for N]` | `for N`; the next statement waits (like `caption`) | 2 s + 1 s per 15 characters, at most 8 s |
| `chapter "Title"` | nothing | |
| `export picture(name = "pump-room" [, hud = true])` | nothing | hud on |

Ramp names: `viridis`, `heat`, `blues`, `traffic` (green, amber, red), `diverging` (blue, white, red). Palette names: `safe`, `bright`.

`subtitle` waits like `caption` on purpose: the timing rule "each statement starts when the one before has ended" has only the 4D exceptions today; narration over a move is `together`.

---

## B. Error messages

### B.1 Structure

```ts
// diagnostics.ts (all new fields optional)
export type Severity = 'error' | 'warning' | 'info';
export interface ScriptDiagnostic {
  severity: Severity;
  line: number; col: number; end: number;
  message: string;                 // what is wrong, in one sentence, with the offending text in backticks
  hint?: string;                   // kept: the old free text; now assembled from the parts below
  code?: string;                   // stable: 'syntax.unknown-statement', 'clash.pending'
  expected?: string[];             // what could stand here, at most 8, most likely first
  suggestions?: string[];          // did-you-mean candidates, best first, at most 3
  fix?: { title: string; edits: Array<{ line: number; col: number; end: number; text: string }> };   // applying it removes this diagnostic
  extension?: string;              // 'clash': the editor links the help group
  related?: Array<{ line: number; col: number; end: number; message: string }>;   // "the handler is defined here"
}
```

- `hint` is rendered from the parts in a fixed order: did-you-mean, then what is expected, then the fix text, then the extension line. `formatDiagnostic` is unchanged, so logs and the status line stay as they are.
- Codes are `<area>.<kebab-name>`; areas are `syntax`, `name`, `block`, `value`, `ext`, `collection`, `look`, and each namespace. A code never changes meaning; a retired code is never reused.
- All text comes from templates (`diagnostics` of the core catalogue file and of each extension). No message string is built inline in the parser or compiler for new code.

Writing rules (the existing voice, made explicit):

1. First sentence says what is wrong and quotes the user's own text in backticks. No jargon: "name", not "identifier"; "text", not "string".
2. Second part says what to write, with a complete example that would compile, using the user's own names where possible.
3. One cause per message. Never "or maybe".
4. Say why when the reason is not obvious ("deleted elements are not in this model").
5. A count over 999 is written with a thin space; lists are cut at 6 with "and N more".
6. Never blame, never "invalid", never "unexpected token".

### B.2 Recovery: one mistake, one message

| # | Rule | Fixes |
|---|---|---|
| R1 | **Every block header is parsed under a guard.** If the header fails, the block is still opened (marked *broken*), its body is parsed for syntax only, and its `end` line is consumed. | F12: today a bad `repeat for each` header gives a second error on `end repeat`. |
| R2 | **Compile continues after syntax errors.** A line that failed to parse becomes an `error` node. The compiler runs in check mode (no score), so name and model errors on other lines show in the same pass. | Today one typo hides every semantic error. |
| R3 | **Poison.** A name whose `put` failed, a handler whose body has an error node, a loop whose source failed and a set whose extension is unavailable are *poisoned*. Any diagnostic that depends on a poisoned thing is dropped. A broken or poisoned loop body is not compiled. | "I do not know the name `n`" after a failed `put ... into n`. |
| R4 | **Once per cause.** Unavailable extension, pending data, inferred connections, missing plan: reported at the first use only; later uses are poisoned silently. | 40 lines using `late` with no plan give one message. |
| R5 | **One error per line**, the leftmost. Warnings on a line with an error are dropped. | |
| R6 | **Unclosed blocks are reported at the opener**, not at the end of the file. A wrong `end` word closes the nearest open block of that kind and reports the blocks it skipped at their own opening lines. Indentation is the tie-breaker when two readings are possible. | Today: "expected end repeat" on the last line. |
| R7 | **Cap:** at most 20 errors, then one line "and N more". Errors are sorted by line. | |
| R8 | Inside a loop or a handler, the existing de-duplication by (line, column, message) stays; the "(inside `name`, called on line N)" suffix moves to `related`. | |

### B.3 How tests pin them

- **Golden cases**, one file per case: `tests/animscript-errors/<code>[-n].case` with three parts: `--- script`, `--- host` (the name of a fixture host: `none`, `fzk`, `plant`, `plant+plan`, `fzk+rev`), `--- expect`. Each expected line is `severity | code | line:col-end | message | hint | fix title`.
- `tests/animscript-errors.test.ts` runs them all and asserts the **exact list**: an extra diagnostic fails the test. This is the cascade guard.
- Invariants over the whole corpus:
  1. every code of every catalogue has at least one case;
  2. every message ends with a full stop, has no `undefined`, `null`, `[object` or `NaN`, and is at most 200 characters;
  3. every `fix`, applied to the script, gives a script that no longer reports that code (fix round trip);
  4. every span lies inside its line and covers at least one character;
  5. N independent mistakes on N lines give exactly N errors (a generated test: pick k cases, join their scripts).
- **Mutation fuzz** (`animscript-recovery.test.ts`, seeded): for each doc example, delete, duplicate or misspell one token; the compiler must not throw, must give at most one error per line, and must name the mutated line in at least 95 % of runs.
- **Docs:** `docs-features/animation-script-errors.md` is a table generated from the catalogues; a test compares it with the code (the same pattern as `animscript-docs.test.ts`).

### B.4 Catalogue (exact wording)

`{...}` are placeholders; the examples show them filled. `Fix:` is the fix title; the edit is the obvious one.

| # | Code | Message | Hint |
|---|---|---|---|
| 1 | `syntax.unknown-statement` | I do not know the statement `ghst`. | Did you mean `ghost`? Fix: Change to `ghost`. |
| 2 | `ext.unknown` | There is no extension called `clsh`. | Did you mean `clash`? The extensions are clash, film, fourd, issues, plant, revision, scan and zones. |
| 3 | `ext.use-word-is-library` (warning) | `use clash` turns on the clash extension; your saved script "clash" is not loaded by it. | For the saved script write `use "clash"` with double quotes. Fix: Add the quotes. |
| 4 | `ext.use-string-is-extension` | There is no saved script called "revision". | For the revision extension write `use revision "earlier.ifc"` without quotes around `revision`. Fix: Remove the quotes. |
| 5 | `ext.option-unknown` | The clash extension has no option `checks`. | Did you mean `check`? Write: use clash check penetration, clearance. |
| 6 | `ext.use-twice` | `use revision` is given twice with different earlier models ("rev A.ifc" on line 1, "rev B.ifc" here). | A script compares with one earlier model. Remove one of the lines. |
| 7 | `ext.unavailable` | `repeat for each clash` needs the clash extension, and it cannot work here: no model is open. | Open a model, then run the script again. |
| 8 | `name.ambiguous` | `critical` could be `fourd.critical` or `plant.critical` here. | Write the full name, or add `use fourd` at the top to choose it for the whole script. |
| 9 | `name.shadows-statement` (warning) | Your handler `highlight` has the same name as the statement `highlight <elements>`; this script calls your handler. | Rename the handler to use the statement. |
| 10 | `name.namespace-typo` (warning) | No column is called `fourdd.percent`, so it reads as empty for every element. | Did you mean `fourd.percent`? |
| 11 | `collection.unknown` | I do not know what to loop over in `clashs`. | Did you mean `clashes`? You can loop over elements, sets, storeys, issues, clashes, changes, activities and systems, or over the items, words, lines and chars of a text. |
| 12 | `collection.item-mismatch` | The things in `changes` are called `change`, not `clash`. | Write: repeat for each change in changes. Fix: Change `clash` to `change`. |
| 13 | `collection.field-unknown` | A clash has no `prioriti`. | Did you mean `priority`? A clash has title, check, severity, priority, status, gap, storey, first, second, x, y and z. |
| 14 | `collection.order-unknown` | I cannot put clashes in order of `distance`. | Did you mean `nearest`? The orders are severity, nearest, route and storey, or any field of a clash; add `descending` to turn it round. |
| 15 | `collection.too-many` | There are 1 240 clashes; a loop can run at most 500 times. | Narrow them, for example: repeat for each clash in clashes where priority = "High". |
| 16 | `clash.pending` (info) | The clashes are worked out when the script runs, so this loop is not checked yet. | Press Run, or Check with data, to work them out now. |
| 17 | `revision.no-earlier` | `new` needs an earlier model to compare with, and none is named. | Add a line at the top: use revision "earlier.ifc". Fix: Add the line. |
| 18 | `revision.earlier-not-found` | I cannot find the earlier model "Plant rev A.ifc". | The stored earlier models are "Plant rev B" and "Plant rev C". On the command line give the file with --earlier. |
| 19 | `revision.deleted-not-here` | `hide deleted` cannot work: deleted elements are not in this model. | They can be shown as ghosts, counted and listed: show deleted, the count of deleted, repeat for each change in changes where category = "deleted". |
| 20 | `fourd.live-set` | `late` is known only while the schedule plays, so it cannot be counted here. | Name a date to count it: the count of late at date "2027-03-01". |
| 21 | `fourd.which-plan` | `fourd.percent` needs one plan, and 2 are loaded ("Tower A", "Tower B"). | Say which at the top: use fourd plan "Tower A". Fix: Add the line. |
| 22 | `scan.no-cloud` | `scan deviation` needs a point cloud, and none is open. | Open a point cloud and align it, then run the script again. |
| 23 | `value.length-unit-missing` | A distance needs a unit: 20 what? | Write 20 mm, 2 cm or 0.02 m. |
| 24 | `value.length-unit-unknown` | I do not know the distance unit `ft`. | Distances are in m, cm or mm. |
| 25 | `plant.no-direction` | `downstream of` needs to know which way the flow goes, and this model does not say (it has no ports with a flow direction). | Say where the flow starts, at the top: use plant flow from where name = "P-101A". `connected to` works without it. |
| 26 | `plant.inferred` (warning) | This model has no ports, so connections are worked out from ends that touch within 20 mm (412 links). | Check the result on a run you know. Change the distance with: use plant tolerance 50 mm. |
| 27 | `plant.nothing-connected` (warning) | Nothing is connected to these 2 elements. | Only distribution elements (pipes, ducts, fittings, valves, pumps and the like) have connections; these are IfcWallStandardCase. |
| 28 | `look.tint-field-empty` | No element here has a value for `firerating`. | Did you mean `Pset_WallCommon.FireRating`? |
| 29 | `look.ramp-needs-numbers` | `ramp heat` needs numbers, and `storey` is text (for example "Erdgeschoss"). | Leave out the ramp to give each value its own colour. Fix: Remove `ramp heat`. |
| 30 | `look.too-many-values` (warning) | `name` has 407 different values here; the 11 most common get a colour and the rest are grey. | Tint by a field with fewer values, or narrow the elements. |
| 31 | `look.legend-empty` | There is nothing for the legend to show yet. | Put a `tint ... by <field>` before it, or list the entries: legend "Status" with red "Late", green "On time". |
| 32 | `look.percent-range` | The amount 140 is outside 0 to 100 percent. | `ghost ... by 85 percent` makes the elements 85 percent see-through. |
| 33 | `zones.unknown` | There is no zone called "Crane 2" at this point of the script. | Did you mean "Crane 1"? A zone exists from its `zone` line until `remove zone`. |
| 34 | `within.live-set` | `within 2 m of active` cannot be worked out: the active elements are known only while the schedule plays. | Use elements of the model, or a date: within 2 m of (active at date "2027-03-01"). |
| 35 | `block.unclosed` | This `repeat` is never closed. | Add `end repeat` after its last statement. Fix: Add `end repeat` after line 12. |
| 36 | `block.wrong-end` | `end if` closes nothing here: the open block is the `repeat` of line 4. | Close the repeat first with `end repeat`. |
| 37 | `film.picture-name` | The picture name "a/b" cannot be a file name. | Use letters, digits, spaces, `-` and `_`: export picture(name = "a-b"). |

Existing messages keep their text; they get a code and, where one is obvious, a fix (for example today's "Expected `times` after the count").

---

## C. EBNF changes

Notation as in `animation-script-grammar.md`. "replaces" means the rule of that name on the page is replaced; everything else is new. Core rules go in the main page; each extension's block goes in its own page `docs-features/animation-script-ext-<ns>.md` and is compared by a test with `ext.grammar.ebnf`. The structure lint (`animscript-grammar-structure.test.ts`) reads all the pages as one grammar.

### C.1 Lexical (§1)

```ebnf
(* replaces Number: a length unit may be glued too. *)
Number        ::= ( Digits ( "." Digits? )? | "." Digits ) ( GluedUnit | GluedLength )?
GluedLength   ::= "mm" | "cm" | "m"                                /* glued: "2m", "20mm" (any case); checked after GluedUnit, so "2s" stays seconds */
```

### C.2 Statements (§2, §2.2)

```ebnf
(* replaces Statement *)
Statement     ::= Simple | Together | Repeat | ForEach | ForEachChunk | While | RepeatWith | If | Def
                | Param | Use | UseExt                               /* only at the top level */

(* replaces ForEach and ForEachIssue: one loop over a collection. *)
ForEach       ::= "repeat" "for" "each" ItemWord LoopName? "in" LoopSource LoopTail* EOL Script "end" "repeat"
ItemWord      ::= QName                                            /* the singular of a collection: element, set, storey, issue, clash, change, activity, system; the plurals elements, sets and issues are accepted as before */
LoopName      ::= Word - "in"                                      /* optional: holds the row, like `it` */
LoopSource    ::= Elements                                         /* when the item is element */
                | QName                                            /* the plural of the collection: sets, storeys, issues, clashes, changes, activities, systems */
LoopTail      ::= "where" ( Criteria | Str )                       /* Str (quoted) for issues: the text of the Issues filter; Criteria over the fields of the collection otherwise */
                | "in" "order" "of" QName ( "descending" | "ascending" )?   /* each tail at most once */
QName         ::= Word                                             /* a name, or namespace "." name: clashes, clash.clashes */

(* `repeat for each issue` without `in issues` stays accepted: *)
ForEachIssueShort ::= "repeat" "for" "each" ( "issue" | "issues" ) LoopTail* EOL Script "end" "repeat"

(* The extension line. `use` + String stays the library form (rule Use). *)
UseExt        ::= "use" ExtName UseOption*
ExtName       ::= "clash" | "film" | "fourd" | "issues" | "plant" | "revision" | "scan" | "zones"
UseOption     ::= ClashOption | RevisionOption | FourdOption | ScanOption | PlantOption   /* each belongs to its extension, sections C.6 to C.10 */

(* replaces Simple: the new one-line statements. *)
Simple        ::= Fly | FlyView | Orbit | SetStmt | ModeStmt | ApplyStmt
                | Visibility | Overlays | SelectStmt | Caption | Label | Hover | Wait | Put | FadeNew | CallStmt | Return
                | ExitRepeat | NextRepeat | ExitHandler | Seed
                | Schedule | At | Tint | Explode | Collapse | Focus | Section
                | Run | Export
                | WalkTo | FlyIssue | Examine | IssueStatus | Complete | Speed | CutLevels
                | AddStmt | SubtractStmt | Log
                | Ghost | Desaturate | Highlight | ClearLook | Legend      /* look, section C.3 */
                | Zone | Route | RemoveZone                                 /* zones, section C.10 */
                | Subtitle | Chapter                                        /* film, section C.11 */
```

### C.3 Look (§3, core)

```ebnf
Ghost         ::= "ghost" Elements ( TintOff | ByPercent )? FadingOpt?
Desaturate    ::= "desaturate" Elements ( TintOff | ByPercent )? FadingOpt?
Highlight     ::= "highlight" Elements ( TintColour )? ( FadingOpt | ForOpt )*
ClearLook     ::= "clear" "look" ( "of" Elements )? FadingOpt?
ByPercent     ::= "by" Expr "percent"?                             /* 0 to 100 */

(* replaces Tint *)
Tint          ::= "tint" Elements ( TintColour | TintBy ) FadingOpt?
TintBy        ::= "by" FieldName TintByOpt*
FieldName     ::= QName | String                                   /* a column: storey, class, fourd.percent, "Pset_WallCommon.FireRating" */
TintByOpt     ::= "ramp" RampName "reversed"?
                | ( "colours" | "colors" ) TintColour ( "," TintColour )*
                | "from" Expr "to" Expr
                | "steps" Expr                                     /* 2 to 9 */
                | "as" ( "categories" | "numbers" )                /* each option at most once; ramp and colours exclude each other */
RampName      ::= "viridis" | "heat" | "blues" | "traffic" | "diverging" | "safe" | "bright"

Legend        ::= "legend" ( "off" | LegendTitle? ( "with" LegendEntry ( "," LegendEntry )* )? ForOpt? )
LegendTitle   ::= String ( "&" StrPart )*                           /* starts with a quoted text */
LegendEntry   ::= TintColour Str
```

Criteria rule 1 of §5 changes from "in a tint only" to: in `tint` and `highlight` a trailing tint colour ends the criteria; in `ghost` and `desaturate` a trailing `off`, `none` or `clear` does; the value-due test is the same.

### C.4 Elements (§5)

```ebnf
(* replaces Elements *)
Elements      ::= ElemBase Relation* | Relation+                   /* the base narrowed by each relation in turn; no base: everything */
ElemBase      ::= "where" Criteria
                | ( "class" | "classes" ) ClassName ( "," ClassName )*
                | "set" String
                | "the" "selection" | "selection"
                | "everything" ( "except" ElemBase )?
                | "it"
                | "elements" String ( "," String )*
                | StateSet                                          /* fourd, section C.6 */
                | ExtSet
                | "(" Elements ")"
ExtSet        ::= ClashSet | RevisionSet | ScanSet                  /* sections C.7 to C.9 */
Relation      ::= Within | ClashWith | PlantRelation | InsideZone
Within        ::= "within" Length "of" ElemBase
                | "near" ElemBase "within" Length                  /* the same, the other way round */
Length        ::= Expr LengthUnit                                  /* the unit is required; a glued unit ("2m") counts */
LengthUnit    ::= "m" | "metre" | "metres" | "meter" | "meters" | "cm" | "mm"

(* replaces StopWord. The second group ends a criteria only at depth 0, only when no value is due, and only with its partner next:
   within + a number, near + the start of an ElemBase, connected + to, upstream | downstream + of, inside + zone, clashing + with. *)
StopWord      ::= "over" | "ease" | "margin" | "fading" | "for" | "with" | "about" | "by" | "then" | "into"
RelationStop  ::= "within" | "near" | "connected" | "upstream" | "downstream" | "inside" | "clashing"
```

`Criteria` and `CriteriaToken` are unchanged; the prose under them gains the `RelationStop` rule. `ElementsArg` is unchanged.

### C.5 Facts (§4)

```ebnf
(* replaces Fact and FactName: any field name; the compiler checks it against what the operand is. *)
Fact          ::= "the" FieldWord "of" Operand
FieldWord     ::= QName - ( "count" | "number" | "names" | "globalids" | "classes" | "storeys" | "types" | "elapsed" | "walked" | "selection" )
```

### C.6 fourd

```ebnf
StateSet      ::= StateWord ( "at" "date" String )? ( "of" "plan" String )?
StateWord     ::= "active" | "completed" | "critical" | "late" | "ahead" | "not" "started"
FourdOption   ::= "plan" String | "date" String
(* Columns for criteria, facts, tint by and label: fourd.activity, fourd.percent, fourd.plannedStart, fourd.plannedFinish,
   fourd.actualStart, fourd.actualFinish, fourd.state, fourd.late, fourd.ahead, fourd.notStarted, fourd.critical, fourd.float. *)
```

### C.7 clash

```ebnf
ClashSet      ::= "clashes" | "clashing"                           /* the elements of every clash */
ClashWith     ::= "clashing" "with" ElemBase
ClashOption   ::= "check" ClashCheck ( "," ClashCheck )*
ClashCheck    ::= "penetration" | "clearance"
(* Columns: clash.count, clash.clashing, clash.worst. *)
```

### C.8 revision

```ebnf
RevisionSet   ::= "new" | "changed" | "deleted" | "changes"       /* changes: new and changed together */
RevisionOption ::= String                                          /* the earlier model: a stored one by name, or an IFC file */
(* Columns: revision.new, revision.changed, revision.category, revision.flags, revision.move. *)
```

### C.9 scan

```ebnf
ScanSet       ::= "scan" "deviation" CmpOp Length
ScanOption    ::= "tolerance" Length
(* Columns, in metres: scan.deviation (95th percentile), scan.max, scan.mean; scan.points. *)
```

### C.10 plant and zones

```ebnf
PlantRelation ::= "connected" "to" ElemBase
                | ( "upstream" | "downstream" ) "of" ElemBase
PlantOption   ::= "flow" "from" ElemBase | "tolerance" Length
(* Columns: plant.system, plant.connections. *)

Zone          ::= "zone" String ZoneShape ZoneOpt* "around" ZoneAnchor FadingOpt?
ZoneShape     ::= "radius" Length
                | "swing" Length ( "from" Expr "to" Expr ( "degree" | "degrees" | "deg" )? )?
ZoneOpt       ::= "height" Length | "inner" Length | ( "colour" | "color" ) TintColour
ZoneAnchor    ::= Elements | Point
Point         ::= "point" Expr "," Expr ( "," Expr )?              /* IFC metres: x, y and, when given, z */
Route         ::= "route" String RouteOpt* "through" RouteStop ( "then" RouteStop )+ FadingOpt?
RouteOpt      ::= "width" Length | ( "colour" | "color" ) TintColour
RouteStop     ::= ElemBase | Point
RemoveZone    ::= "remove" ( ( "zone" | "route" ) String | "zones" ) FadingOpt?
InsideZone    ::= "inside" "zone" String
```

### C.11 film

```ebnf
Subtitle      ::= "subtitle" Str ForOpt?
Chapter       ::= "chapter" Str
(* A still: the Export statement with the short operator name picture (film.picture):
   export picture(name = "pump-room"). No new production. *)
```

### C.12 Other pages of the grammar

- §6 `ReservedName`: **unchanged**. The prose gains: the new first words (`ghost`, `desaturate`, `highlight`, `clear`, `legend`, `zone`, `route`, `remove`, `subtitle`, `chapter`) are not reserved; a handler of that name wins, with a warning.
- §9 keywords table: one row per extension, generated from `ext.grammar.keywords`.
- §10 limits: tint categories 12; tint steps 2–9; zones alive at once 50; rows fetched per collection 5 000; loop rows 500.
- §11 timing: the rows of A.10.

---

## D. Work split

One prerequisite piece, then three parallel pieces. The prerequisite exists because every feature today would edit the same two `switch` statements (F11).

### D.0 Piece K — kernel (first, alone, as small as possible)

Owns, and is the **only** piece that edits, these shared files:

`src/anim/script/{lexer,parser,ast,compiler,diagnostics,scriptHelp,highlight,examples,runner}.ts`, `src/anim/score.ts`, `src/anim/viewerHost.ts`, `src/anim/scriptPanel.ts`, `src/plugins/animScript.ts`, `src/query/table.ts`, `docs-features/animation-script-grammar.md`, `docs-features/animation-script.md`, `tools/skill-check`.

Delivers:

1. `ext/types.ts`, `ext/registry.ts`, `ext/host.ts` (A.9); parser and compiler hooks; `use <ext>`; name resolution (A.4); soft keywords.
2. The generic loop with the core collections `elements`, `sets`, `storeys`; `issues` wired as a collection over the existing code; `fourd` and `issues` declared in the registry (no code moved).
3. `Elements` with relations, `everything except`, `( )`, `Length` and glued length units; `within N m of` (core).
4. `prepareScript`, the `pending` mode, the per-extension data cache.
5. Diagnostics v2 (B.1), recovery R1–R8, the core catalogue, the golden-case runner and its invariants.
6. All new cue kinds and `ElementRef` variants in `score.ts`; `registerCueRunner`; `registerColumns`.
7. **Stubs for every extension**, registered and imported: `ext/{clash,revision,fourd,scan,plant,zones,film,look}/index.ts` each exporting an empty `ScriptExtension`, plus an empty host file `src/plugins/scriptExt/<ns>.ts` each. The parallel pieces fill these files and add files beside them; they never touch an index.
8. Grammar page: sections C.1, C.2, C.4, C.5, C.12 and an index of the extension pages; stub pages `animation-script-ext-<ns>.md`.

Acceptance:

- The whole existing test suite passes unchanged.
- Golden-score test: every doc example and `examples.ts` entry gives the same Score JSON as before the piece.
- `ext-registry.test.ts`: a toy extension registered in the test contributes a statement, a set, a relation, a collection, a column, a diagnostic and a help entry; each is reachable short and qualified; a second toy extension with the same short name gives `name.ambiguous`; a handler of the same name wins with `name.shadows-statement`.
- `where connected = true` and `where name = within` still parse as criteria.
- Recovery: catalogue cases 1, 11, 12, 35, 36 and the mutation fuzz.
- On `models/AC20-FZK-Haus.ifc`:

```xrayanim
repeat for each storey in storeys in order of elevation
  isolate where storey = the name of it fading over 1 seconds
  caption the name of it && "(" & the count of it & " elements)" for 2 seconds
end repeat
show everything
hide everything except class IfcSlab within 1 m of class IfcStair
```

  Expect two passes ("Erdgeschoss", then "Dachgeschoss") and a non-empty last set.

### D.1 Piece A — look, tint by, legend

Files: `src/anim/script/ext/look/**` (statement compile, ramps, bucketing, catalogue, help, grammar text for C.3), `src/anim/look/**` (new: cue runner, legend content), `src/anim/fourd/viewerSink.ts` and `src/anim/fourd/cues.ts` (saturation and highlight channels; ghost alpha as a separate factor), `src/anim/hud/legend.ts` (generic entries), `src/plugins/scriptExt/look.ts`, `docs-features/animation-script-ext-look.md`, tests `animscript-look*.test.ts`.

The kernel parses `ghost`, `desaturate`, `highlight`, `clear look`, `legend` and `tint ... by` (they are core grammar) into tree nodes; this piece compiles and plays them.

Acceptance:

- Unit: bucketing (categorical order by frequency, ties by value; numeric equal steps; `from`/`to` clamp; NULL values are left untinted), ramps return the documented colours, catalogue cases 28–32.
- Score: `ghost X by 60 percent fading over 2 seconds` gives one `look` cue, dur 2, ghost 0.6; `tint ... by` gives one `tint` cue per bucket and no other cue.
- Player: after `ghost` then `hide ... fading`, then `show`, the element is back at the ghost alpha, not at 1.
- On FZK-Haus:

```xrayanim
tint everything by class fading over 1 seconds
legend "Element class"
wait 2
clear look fading over 1 seconds
legend off
ghost everything except class IfcWindow, IfcDoor by 85 percent fading over 1 seconds
highlight class IfcDoor orange for 3 seconds
desaturate class IfcSlab
tint class IfcWindow by "Pset_WindowCommon.IsExternal"
legend "External windows" for 4 seconds
```

  Expect: no errors; the first `tint` gives at most 12 tint cues; the legend cue lists the same labels in the same order; a recorded frame at t = 3 s contains the legend panel (pixel test on the HUD layer).

### D.2 Piece B — data sets

Files: `src/anim/script/ext/{clash,revision,fourd,scan,plant}/**`, `src/plugins/scriptExt/{clash,revision,fourd,scan,plant}.ts`, `src/revision/transient.ts` (new) and one new entry in `src/ops/reviewOps.ts` (`revision.diff`), `src/plant/graph.ts` (new: graph, inference, direction), loader: `src/types.ts` (`relations.flow?`), `src/model/ifcRaw.ts`, `src/model/ifcBuild.ts`, `src/model/loader.ts`, `tools/ifc2glb.py`; `src/pointcloud/deviation.ts` + `surface.ts` (attribution); `src/anim/fourd/runner.ts` (`behind`, `ahead` sets); `tests/fixtures/make_ifc_fixtures.py` (a ports fixture, a rev A / rev B pair); the five extension doc pages; tests.

Order inside the piece, by value and risk: clash → fourd → revision → plant → scan.

Acceptance:

- Unit, pure: graph from ports; inferred graph on a three-pipe fixture; direction from a source; `diffModels` through `revision.diff` leaves the revision store and the ledger untouched (assert on a spy backend); state at a date from a synthetic plan; per-element aggregation of deviations on a synthetic plane.
- Catalogue cases 7, 13–27, 34.
- On `models/Process-Plant.ifc`:

```xrayanim
use plant flow from where name contains "V-301"
put the count of clashes into n
caption n & " penetrations" for 2 seconds
repeat for each clash in clashes where priority = "High" in order of nearest
  fly to it over 1.5 seconds margin 3
  highlight it red for 2 seconds
  caption the title of it for 2 seconds
  if index >= 5 then exit repeat
end repeat
isolate class IfcValve downstream of where name contains "P-101A" fading over 1 seconds
caption the count of (connected to where name contains "P-101A") & " elements on the P-101A run"
repeat for each system in systems
  isolate it fading over 0.5 seconds
  caption the name of it for 1 seconds
end repeat
```

  Expect: `plant.inferred` warning exactly once and no error; 18 passes of the system loop; the downstream set is non-empty and contains no element upstream of P-101A according to `models/Process-Plant.truth.json` line data (the builder checks which truth fields allow this and says so if none do); the clash count equals the count the Penetrations panel shows for the same scope, and the builder records the number in the test. `models/NOTE.md` describes a cable tray through the east wall of the MCC building, so at least one row is expected; if the default scope gives zero, the acceptance model for the clash loop moves to a fixture and that is reported.
- On FZK-Haus with a demo plan (`src/anim/fourd/demoPlan.ts`) and the rev A / rev B fixture pair:

```xrayanim
use fourd plan "Demo"
use revision "fzk-rev-a.ifc"
tint everything by fourd.percent ramp traffic reversed
legend "Percent complete"
caption the count of (late at date "2027-03-01") & " elements late on 1 March"
schedule "Demo" over 20 seconds
at date "2027-03-01"
  highlight late red
select where class = IfcWallStandardCase and revision.changed
repeat for each change in changes where category = "new"
  fly to it over 1 seconds
end repeat
show deleted
```

  Expect: no error; `highlight late` compiles to a `look` cue with `{schedule: 'behind'}`; the `at date` count is a number in the caption text; `hide deleted` in place of the last line gives exactly catalogue case 19.

### D.3 Piece C — zones, film, CLI

Files: `src/anim/script/ext/{zones,film}/**`, `src/anim/zones/**` (new: three.js overlay, shapes, cue runner; the pattern of `src/anim/fourd/tempWorksLayer.ts`), `src/plugins/scriptExt/{zones,film}.ts`, `src/anim/record/session.ts` + new `src/anim/record/sidecars.ts` (WebVTT subtitles, WebVTT chapters, stills), one new operator `film.picture` in `src/ops/exportOps.ts`, `tools/xray.mjs` (one command entry), `tools/xray/film.mjs` (new), the two doc pages, tests.

`xray film`:

```
xray film script.xrayanim model.ifc --out DIR
          [--size 1920x1080] [--fps 30] [--format mp4|webm|png] [--stills-only] [--check] [--json]
          [--param name=value]... [--use-dir DIR] [--earlier old.ifc] [--plan build.4d.json] [--issues file] [--cloud file]
```

Writes `DIR/<script>.mp4` (or webm, or frames), `<script>.vtt`, `<script>.chapters.vtt`, `stills/<name>.png`, `film.json` (duration, chapters with times, stills, diagnostics). `--check` compiles only and prints the diagnostics; exit 0 clean, 2 on script errors, 5 when Chromium is missing (the code `xray-4d render` uses). It reuses the page driver of `tools/xray-4d/commands.mjs` by import; it does not change that file's behaviour.

Acceptance:

- Unit: zone shape geometry (disc, sector with inner radius, route ribbon); `inside zone` on boxes; VTT writers (times, escaping); picture name sanitising; catalogue cases 33, 37.
- Score: `chapter` gives one instant cue; `subtitle` waits; `export picture` gives an `op` cue with `export: true`.
- Recording: a 6-second script with two chapters and three subtitles gives a `.vtt` with three cues and a chapters file with two entries at the cue times; with captions off in the export options the subtitles are still in the sidecar.
- On Process-Plant (CLI, needs Playwright; skipped with a clear message when it is absent):

```xrayanim
chapter "Pump area"
fly to where name contains "P-101" over 2 seconds
zone "Exclusion P-101A" radius 3 m colour red around where name contains "P-101A" fading over 1 seconds
subtitle "Keep 3 metres clear of P-101A while it is lifted." for 4 seconds
export picture(name = "p101-exclusion")
zone "Crane" swing 18 m from 20 to 200 degrees height 12 m colour orange around point 10, -8, 0
route "Delivery" width 3 m through point -5, -12 then point 10, -12 then where name contains "P-101A"
chapter "What is inside the swing"
highlight class IfcPipeSegment inside zone "Crane" yellow for 3 seconds
export picture(name = "crane-swing")
remove zones fading over 1 seconds
```

  `xray film plant.xrayanim models/Process-Plant.ifc --out out` must give: a video of the score's duration (± one frame), two PNG files of the requested size that are not blank and differ from each other, two chapters, one subtitle cue, `film.json` with no diagnostics. `--stills-only` gives the two PNG files and no video.
- On FZK-Haus: `zone "Scaffold" radius 2 m height 6 m around class IfcStair` draws inside the model bounds (overlay box test).

### D.4 Merge order

1. **K.** Tag it. A, B and C branch from the tag.
2. **A** (look). Smallest surface outside its own folders; B's and C's acceptance scripts use `highlight` and `tint by`.
3. **B** (data sets).
4. **C** (zones, film).

After K, the three pieces share no file. The places that look shared are covered: registration (K's stubs), cue dispatch (`registerCueRunner`), columns (`registerColumns`), docs (one page each), operators (B adds to `reviewOps.ts`, C to `exportOps.ts`). If B or C finds it needs a change in a kernel file, it asks for a kernel patch; it does not edit the file.

Final gate after all merges: the union of the acceptance scripts in one file per model compiles with no error; the generated error page and keyword table match the code; `gen-operators-doc` output is regenerated.

---

## E. Risks, and what to cut or defer

| # | Risk | Why it is real | Mitigation / cut |
|---|---|---|---|
| 1 | **Upstream / downstream has no data.** | F5, F6: no direction in the loader, no ports in any sample model. | Ship `connected to` and `systems` first. Direction through `use plant flow from`. **Defer** port `FlowDirection` in the two loaders if the fixture work grows; the syntax does not change when it lands. Do not regenerate `Process-Plant.ifc` with ports in this increment: its bytes and truth file are pinned by other tests. |
| 2 | **Inferred connectivity is wrong on real models** (crossing pipes that touch, insulation, gaps). | Bounds-based touching is a heuristic. | Restrict to the same system when systems exist; warn once with the link count (case 26); tolerance option. If precision on the plant model is poor against the truth file, cut inference to "same system" and say so in the message. |
| 3 | **Kernel refactor regresses old scripts.** | Two 1 650-line files, heavy doc-coupled tests. | Golden-score gate recorded before the piece; do not move `fourd` / `issues` code; soft keywords; relation stops need a partner word. |
| 4 | **Prepare step complicates the editor** (stale data, a compile that is "not really checked"). | New concept: `info` severity and pending mode. | Keep the rule simple: Check never computes heavy data, Run always does. If it proves confusing, **cut** pending mode: the editor shows "press Run to check this script" for scripts that use clash, revision or scan. |
| 5 | **Scan deviation per element.** | F7: needs attribution that does not exist, plus a loaded and aligned cloud; no sample cloud was seen under `models/`. | **First to cut.** Ship the grammar and the `scan.no-cloud` message; defer the computation. |
| 6 | **`deleted` elements.** | They are not in the head model; ghosts need base triangles, which a transient compare must keep in memory. | Ship count, list, loop and `fly to` (bounds only). **Defer** `show deleted` as ghosts if memory or the ghost overlay coupling is a problem. |
| 7 | **Desaturate.** | F9: no saturation channel; touches the shader path. | Fallback: blend the element colour towards its own grey through the existing tint channel. Not exact for textured or mode-shaded elements; say so in the help line. |
| 8 | **Ghost alpha vs visibility fades vs 4D alpha.** | Three writers of one alpha. | One multiply in the sink: visibility × schedule × ghost. A unit test per pair. |
| 9 | **Chapters inside the MP4.** | Not checked whether the muxer library (mediabunny) writes a chapter track. | Sidecar WebVTT chapters and `film.json` are the deliverable. Embedding is a stretch goal. |
| 10 | **Stop-word and soft-keyword edge cases.** | A column or value named `within`, `near`, `inside`. | Partner-word and value-due tests; quoted values always safe. If a real conflict shows up, drop the `near X within N m` alias and keep `within N m of X`. |
| 11 | **The revision compare from a browser needs the earlier file.** | A script cannot open a file by path in the viewer. | Stored earlier models by name; otherwise a picker during prepare (Run is a user gesture); `--earlier` on the CLI. |
| 12 | **Live vs dated schedule sets confuse people.** | `late` (live) and `late at date "..."` (fixed) look alike. | The message of case 20 teaches the dated form. If it still confuses, make a bare state word outside a running schedule mean "at the data date" — a later, compatible widening. |
| 13 | **Score size.** | Compile-time sets become GlobalId lists; `tint by` on a large model writes every id once. | Fine for the 5 000-cue cap. If scores get heavy in packed pages, add a shared id-list table to the score (additive) later. |
| 14 | **Unverified numbers in the acceptance tests.** | The penetration count on the plant model and the usable fields of the truth file were not checked. | Stated in D.2; the builder records real numbers or moves the case to a fixture and reports it. |

Cut order if time runs out: scan computation (5) → `inside zone` → loop `LoopName` → `near ... within` alias → ghosts for `deleted` (6) → port flow direction in the loaders (1) → MP4 chapter embedding (9). None of these changes syntax that the rest depends on.

Not in this increment, on purpose: moving `fourd` and `issues` code into extension folders; third-party extensions; set algebra between element expressions beyond relations and `everything except`; units other than metres and seconds.

---

## Kernel notes

Written by piece K. Where the build differs from the text above, this section wins.

**Seams (exact names).** `registerExtension`, `withRegistry`, `findStatement/findSet/findRelations/findCollection/findColumn` in `src/anim/script/ext/registry.ts` (`registerExtension` is re-exported by `ext/host.ts`); `registerColumns` in `ext/host.ts` (it calls `registerExtColumns` of `src/query/table.ts`); `registerCueRunner(kind, factory)` and `cueRunnerFor` live in `src/anim/cueRunners.ts` and are re-exported by `ext/host.ts`; `prepareScript`, `collectNeeds`, `clearPrepared` in `src/anim/script/prepare.ts`; `runScriptPrepared` in `runner.ts`; `CompileOptions.prepared`, `CompileResult.pending`; `PENDING`, `isPending`, `isUnavailable` in `ext/types.ts`; `makeError` in `ext/registry.ts`; the core catalogue in `ext/catalogue.ts`. Stubs: `ext/{look,fourd,issues,clash,revision,scan,plant,zones,film}/index.ts` and `src/plugins/scriptExt/<ns>.ts` (imported once by `scriptExt/index.ts`, which `plugins/animScript.ts` imports).

**Deviations.**

1. *Where two things live.* The leak rule (`animscript-docs.test.ts`) forbids any module outside the script modules from importing them, so the cue-runner registry is in `src/anim/cueRunners.ts` and the column type `ExtColumnDef` is in `src/query/table.ts` (`ext/types.ts` re-exports it as `ColumnDef`).
2. *Old messages stay.* Existing tests pin the old wording of "no `end repeat`", "`end if` does not match", "Expected `times`" and the like. Catalogue cases 35 and 36 (`block.unclosed`, `block.wrong-end`) apply to the new generic loop (`repeat for each <item> in <collection>`); the old forms keep their text and have no code. Their cases are `block.unclosed-plain.case` and `block.wrong-end-plain.case`.
3. *R2 changed one old test.* `animscript-compiler.test.ts` "a syntax error stops before the compile" pinned the behaviour R2 removes; it now asserts both errors and a null score.
4. *R5 and R7.* One error per line and the 20-error cap are applied to the merged list (`tidy` in `compiler.ts`); the cap line is an `info` (`syntax.more-errors`) so the "one error per line" invariant holds.
5. *Look statements.* The kernel parses `ghost`, `desaturate`, `highlight`, `clear look`, `legend` and `tint ... by` into the tree nodes `look`, `legend` and `tint` (with `by`). The look extension compiles them through `ScriptExtension.handles.{look,legend,tintBy}`; without it they give `ext.not-built`.
6. *CompileCtx additions* (so extensions never reach into the compiler): `allIds`, `fact`, `bounds`, `site`, `options`. Bounds come from the `xMin..zMax` columns of the model table.
7. *Custom sets.* `SetDef.how.parse` runs after the set words have been read. A relation is reachable by `ns.word` too.
8. *Old loops keep their nodes.* `repeat for each element in ...` without a name or a tail is still `forEach`; `repeat for each issue` is still `forEachIssue`. Everything else is `forEachIn`.
9. *Catalogue.* `name.elements-expected` was dropped (the old "Expected which elements" text stays, without a code). `ext.not-built`, `ext.pending`, `collection.needs-model`, `value.length-not-here`, `syntax.expected-word` and `syntax.more-errors` were added.
10. *Not done here.* The generated `animation-script-errors.md` table and its test; the Script tab does not call `prepareScript` yet (no extension prepares anything; `runScriptPrepared` is ready for the first one); `docs-features/animation-script.md` is unchanged. The grammar rules `ExtStmt`, `UseOption`, `ExtSet`, `ExtRelation` are generic placeholders until the extension pages carry their own.

**Tests added.** `ext-registry.test.ts`, `animscript-errors.test.ts` (+ `animscript-errors/*.case`), `animscript-recovery.test.ts`, `animscript-stopwords.test.ts`, `scriptk-fzk.test.ts`, helpers in `scriptk-helpers.ts`; the grammar-structure test reads the extension pages too.
