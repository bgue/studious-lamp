# Script objects and checks (Part 1b)

Status: approved by the owner, 2026-12-16 (see Decisions at the end). Built in the order A, D and E, B, C; all four steps are built. Part 1 (try/catch, `is`, `is empty`, counting) is built; see `script-apps.md`. Step A (the full property index, `is unknown`) is built, see `web/docs-features/properties-full.md`. Parts D (`matches`) and E (units, `in <unit>`, fire ratings) are built. Step B (objects you can name and ask, relations) is built. As built: `height`, `width` and `depth` are always the box sizes (`property "Height" of it` reads a property of that name); a type object is a class with one type text (`the type of it`); `view` elements are the visible ones from the saved view (no hide list: all elements); `file "x"` is also a form; `issue` is named by number, `#n` or guid; an object in an element position gives itself or its elements; `the count of <list>` is the number of items; a value in parentheses is told from criteria by its start; objects as operator parameters are the GlobalId (element, issue guid) or the name. Step C (check blocks) is built, see `web/docs-features/script-checks.md`. As built: the results, the store of the last run and the report code live in `web/src/checks/` (the leak rule keeps `src/ops` from importing `src/anim/script`), `report.write` is in `src/ops/checkOps.ts`; `check` and `expect` stay legal names for values (only `where` was a reserved word already); a `check` stands at the top level of a task only; an element for which `where` is false is not applicable and is not counted; any unknown value read by a `where` or `expect` line (except under `is unknown`) gives "not checked" with the reason `Cannot tell: <condition>`; the BCF author is always `unknown`, and `report.write` has no `poll` of its own: it says `poll_refused` when no check has run; a second click on the failed count takes the tint off; `sets.save` gained an optional `from` (a list of GlobalIds) so `failures of check` can feed it; `xray check` runs the viewer in a headless Chromium (as `xray film` does) and `xray live` prints each rule's counts from the task log.

## Why

Part 1 made property checks readable: `if property "Pset_WallCommon.IsExternal" of it is empty then`. Three things still keep the script language from being a good tool for model validation:

1. **The viewer does not keep all properties.** Each element record holds at most 24 properties. In the browser only the attributes, the single values of the `Pset_*Common` sets and a short list of base quantities are read (`PropsMode` `common`, `model/ifcProps.ts`). Text is cut to 80 characters and numbers to 4 significant digits. A check on any other property finds it empty, and the script cannot tell "missing in the file" from "not kept by the viewer". This is a correctness problem, not a convenience.
2. **Scripts cannot follow relations.** `the storey of it` is text. There is no way to ask which wall a door sits in, what an element is part of, or what its type says. Many real rules need this: "a door in a fire wall has a fire rating at least the wall's".
3. **A check has no shape.** Today a check is a loop, counters and `log`. A validation should give a table of rule, element, result and reason, show the failures in the model, and give the command line an exit code.

HyperCard was easy to write because everything could be named and asked: `the name of card 3 of background "Invoices"`. This part gives our nouns the same treatment.

## What the model keeps today

| Data | Kept | Where |
|---|---|---|
| Name, class, storey, material, GlobalId, bounds | yes | `ElementRecord` |
| Properties | at most 24 per element, `common` mode only, cut and rounded | `ElementRecord.props` |
| Values | SI units already (m, m², m³, kg) | `ifcProps.ts` |
| Type object | its name only (`type`) | `fieldText` |
| Opening and filler (door or window in a wall) | yes | `Relations.hosts`, `voids`, `fills`, `openings` |
| Aggregation (part of) | yes, only where both have geometry | `Relations.parts` |
| Port connections | yes | `Relations.ports` |
| Systems | yes | `Relations.systems` |
| Zones, facility, partitions | yes, as query columns | `query/table.ts` |
| Space boundaries, space containment | no | |
| The original file | yes, as a Blob, while the model is open | `ifcsave/source.ts` `sourcesOf` |

The original file and the STEP indexer used by IFC save (`ifcsave/stepIndex.ts`, pure, no WASM) make the first fix possible without reading the file again with web-ifc.

## Part A: every property, when a script asks

- **The full property index.** When a script reads a property that is not in the element record, the viewer builds an index of the properties of the source files: every property set and quantity set, through `IfcRelDefinesByProperties`, and the property sets of the type object through `IfcRelDefinesByType`. It uses the STEP index in a worker, once per model, and keeps it while the model is open.
- No cap, no cutting, no rounding. Values are converted to SI like the record values.
- An instance value wins over a type value of the same name. `the source of property "X" of it` is `instance` or `type`.
- It is built in the background once the model has loaded (Decisions, 2), so the Properties panel and the queries use it too. A script that reads a property before it is ready waits for it, with progress.
- **No source file** (a packed page, a glb with its sidecar, a model opened before this change): reads fall back to the record. A property that is not in the record is then **unknown**, not empty.
- **Three states:** `is empty` is true when the file has no value. `is unknown` is true when the viewer cannot know (no source, or the index failed). In a check, an unknown result is "not checked", never a pass or a fail.
- The index stays in memory only. It is never in params, share links, views, presets or packed pages, like the source itself.
- Progress shows in the status chip of the script ("Reading properties: 40 %"). Stop cancels it.

## Part B: objects you can name and ask

### Kinds and how to name them

| Kind | Written | Its text (when used as text) |
|---|---|---|
| element | `it`, `element "2O2Fr$t4X7Zf8NOew3FLOH"` | the name, or the GlobalId when it has none |
| storey | `storey "Level 2"`, `the storey of it` | the name |
| type | `the type of it` | the type name |
| set | `set "Fire doors"` | the name |
| system | `system "Heating"`, `the systems of it` | the name |
| view | `view "Entrance"` | the name |
| issue | `issue 12` | the title |
| file | `the file of it` (a federation source) | the file name |
| model | `the model` | the model name |

An object used where text is expected gives its text, as HyperTalk did. So today's scripts keep working: `"On " & the storey of it`, `where storey = the storey of it` and `the storey of it = "Level 2"` still mean what they mean now. What is new is that you can ask the object more.

### Facts

| Kind | Facts (`the <fact> of <object>`) |
|---|---|
| element | name, class, globalid, material, storey, type, file, height, width, depth, volume (bounds, m), `property "X"` |
| storey | name, elevation, `the elements of` |
| type | name, class, `property "X"` (the type's own sets), `the elements of` (its instances) |
| set | name, `the elements of` |
| system | name, `the elements of` |
| view | name, `the elements of` (the visible ones) |
| issue | title, status, priority, number, `property "X"`, `the elements of` |
| file | name, schema, `the elements of` |

### Relations

| Written | Gives | From |
|---|---|---|
| `the host of it` | the wall or slab a door or window fills, or empty | `Relations.hosts` |
| `the fillers of it` | the doors and windows in a wall or slab | `Relations.hosts` |
| `the openings of it` | the number of openings in an element (openings have no record of their own) | `Relations.openings` |
| `the parent of it` | the element it is part of, or empty | `Relations.parts` |
| `the parts of it` | its parts | `Relations.parts` |
| `the connected of it` | the elements its ports connect to | `Relations.ports` |
| `the systems of it` | the systems it belongs to | `Relations.systems` |
| `the elements of <storey, type, set, system, view, issue, file>` | the elements | |

- A relation that gives many is a list of objects. `repeat for each door in the fillers of it` loops over it. `the count of the fillers of it` counts it.
- A relation that gives one gives empty when there is none, so `if the host of it is empty then` works.
- Space containment is left out: the model does not keep space boundaries, and a guess from bounding boxes would be wrong too often for a check. It can come later from the source file, like Part A.

## Part C: check blocks

```xrayanim
check "Doors in fire walls are rated" for each door in class IfcDoor
  where property "Pset_WallCommon.FireRating" of the host of it is not empty
  expect property "Pset_DoorCommon.FireRating" of it is not empty else "The door has no fire rating"
  expect property "Pset_DoorCommon.FireRating" of it >= property "Pset_WallCommon.FireRating" of the host of it else "Rated lower than its wall"
end check

check "Door names" for each door in class IfcDoor as warning
  expect the name of it matches "D-###" else "Name is not D-###"
end check
```

- `check "<rule>" for each <word> in <elements>` opens a rule. `<word>` is a name for the element (`door`); `it` works too.
- `where <condition>` lines narrow the elements: an element that fails a `where` is not checked (not applicable).
- `expect <condition> [else "<reason>"]` lines are the tests. They run in order; the first that fails gives the result and the reason. Without `else`, the reason is the condition's own text.
- `as warning` makes failures warnings instead of errors. The default is error.
- A run-time error inside a rule (Part 1's errors) makes that element "error" with the error's message; the other elements are still checked.
- Results per element: **pass**, **fail**, **warning**, **not checked** (a `where` failed, or an `expect` met an unknown value) or **error**.
- `check` blocks are statements of task mode. A script may hold many, with ordinary statements around them.

### Results

- `the results of check "Doors in fire walls are rated"`: a list of records {rule, globalid, name, class, result, reason, line}. `the checks` lists the rules with their counts.
- **In the viewer:** after the run, the Script tab shows one line per rule with its counts. A click on a rule selects its failures; a click on the count tints them. Nothing is changed in the model unless the script says so.
- **Statements for the failures:** `select failures of check "…"`, `tint failures of check "…" red`, `run sets.save(name = "…", from = failures of check "…")`, and `run issues.createOn(...)` as today.
- **`report.write(name, format = csv | json | bcf)`**: an export operator (it asks first, like every export). It writes every result of the run. `bcf` writes one topic per failure, with its element selected.
- **Command line:** `xray check rules.xrayanim model.ifc [--report out.csv] [--json]` runs the checks headless. Exit codes: 0 all passed or warnings only, 4 some failed, 2 script errors, 3 the run failed. `xray live` prints each rule's counts after a `check` block.

## Part D: `matches`

`<text> matches "<pattern>"` tests a whole text against a simple pattern. It is safe in shared pages: no regular expressions, linear time.

| In the pattern | Means |
|---|---|
| `#` | one digit |
| `@` | one letter |
| `?` | one character |
| `*` | any run of characters, also none |
| `[A-C]`, `[XYZ]` | one character of the set |
| `\#`, `\*` | the character itself |

Case is ignored unless written `matches exactly`. Examples: `"D-###"`, `"*-EXT-*"`, `"[A-D]##.@"`.

## Part E: units in comparisons

- A number may carry a unit: `2.1 m`, `900 mm`, `90 cm`, `12 m2`, `0.5 m3`, `30 kg`. It becomes SI (m, m², m³, kg), the unit of the property values.
- `expect property "Qto_DoorBaseQuantities.Width" of it >= 900 mm` compares in metres. A bare number compares with the SI value as today.
- `the height of it in mm` gives a number in that unit, for a reason text.
- Units of different kinds (m against m²) are a check-time error.
- Fire ratings compare on a scale of minutes (see Decisions, 3). As built: a plain number (`60`) is a rating only next to a rating with letters or a duration word, so `60` against `60` stays a number compare; a duration without letters (`1 h`) has no class, so it never satisfies the letters rule of a classed rating; `=` also needs the same letters. Units are spelled `m`, `cm`, `mm`, `m2`/`m²`, `m3`/`m³`, `kg` (also `metres`, `meters`, `kilograms`), glued or after a space; the kind check is made only where both sides are unit literals in the script. Other text values compare as text unless both sides read as numbers.

## IDS

An IDS file (buildingSMART Information Delivery Specification) maps onto check blocks: an applicability is a `for each ... where`, a requirement an `expect`. A later step can translate an IDS file into a check script the user can read and edit. This part does not read IDS files.

## Policy

- Checks only read, unless the script itself runs a write or export operator. The usual rules apply: write operators ask once per run, exports ask each time.
- Results stay in the page. They leave it only through `report.write`, sets or issues, which the user approves.
- Reviewer names are never put in results or reports.

## Build plan

| Step | Content | Size (lines, with tests) |
|---|---|---|
| A | Full property index from the source (worker, STEP index, type sets, instance over type, SI), `is unknown`, fallback without a source | 600 |
| B | Object values (kinds, text form, equality), facts, relations, `the elements of`, `repeat for each <word> in` a list of objects | 700 |
| C | `check` / `where` / `expect` / `as warning`, results, Script tab lines, `failures of check`, `report.write`, `xray check` | 700 |
| D | `matches` | 120 |
| E | Units on numbers, `in <unit>` | 200 |
| Docs | `docs-features/script-checks.md`, the grammar and errors docs, a manual chapter, CHANGELOG | |

About 2,300 lines. The order A, then D and E (small), then B, then C lets each step ship alone. A fixes a real correctness problem for every property read, with or without checks.

### Tests

- Unit tests for each part, with a small IFC fixture that has type property sets, a property outside `Pset_*Common`, a long text value and a door in a rated wall.
- The five real models of `scratchpad/rv`: a rule set (`fixtures/checks/basic.xrayanim`) whose counts are recorded once and compared afterwards.
- A smoke `bench/smoke-script-checks.mjs` (not in `smoke:fast`): run a check script in the studio, click a rule to select its failures, write a CSV report, and run `xray check` for its exit code.

## Decisions (owner, 2026-12-16: "yes to all")

1. **Unknown is a third state.** A check does not stop when it cannot know; the element is "not checked".
2. **One source of truth.** The full property index also feeds the Properties panel and the queries (`where`, sets, the search bar), not only scripts. It is built in the background after a model with a source file loads, not on the first script read. Until it is ready, the 24-property record answers, and the Properties panel says "Reading all properties…". The index columns join the model table like the extension columns (`setExtensionColumns`). A setting `model.properties.full` (default on) turns it off for very large files.
3. **Fire ratings have a scale.** When both sides of `<`, `<=`, `>`, `>=` or `=` read as fire ratings, they compare by minutes: `EI 60`, `REI 90`, `E 30`, `F60`, `F 60`, `60 min`, `60`, `1 h`, `1 hr`, `2 HR`. For `>=` and `>` the left side must also have every letter of the right side's class (`REI 60 >= EI 60` is true, `E 60 >= EI 60` is false). `the minutes of <rating>` gives the number. A value that does not read as a rating compares as text, as before.
4. **IDS files will be read directly** by `xray check` and the viewer, in a later step after C. Translating an IDS file into a check script stays as a way to see and edit it.
