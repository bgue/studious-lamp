# Field issues

Status: design, not built. Contract: `web/src/issues/fieldTypes.ts` (types only). Builds on `views-and-issues.md`, `agent-mcp.md` section 6, `activity-ledger.md`.

## 1. What it is

A list of work needed in the field (RFIs, punch items, inspections, work orders), imported from a file or made in the viewer. Each issue has a type, a level and its own property sets, sits on a named element or at a point, and can be filtered by any of those. The filter drives both the list and the pins in 3D, and can be saved as an issue search set.

An issue stays a BCF topic. Nothing here makes a second kind of object: the field data is one optional block on `BcfTopic`.

### What the code already gives, and what it does not

| Found | Consequence |
| --- | --- |
| `BcfTopic.topicType` is free text; `DEFAULT_TYPES` in `bcf/controller.ts` | Type needs no new field. Add the four seeds to the list. |
| `BcfPin` has `position`, `elementGuid`, `local` | Anchoring needs no new pin type. A pin on an element uses `local: [0,0,0]` (bounds centre) and follows the element. |
| `bcf.adoptTopics(topics)` adds topics without a capture; `createTopics` stages the camera per topic | Import and bulk create build topics as data and adopt them once. No snapshot and no viewpoint per row. |
| `ElementRecord.props` holds at most 24 entries, strings cut to 80 characters (`model/ifcProps.ts`) | The tag property may not be loaded at all. `Attr.Tag` and `name` always are. See 4.5. |
| `src/identity` matches by exact `XR_Identity.Uid` against its own export manifest | It does not solve tag matching. Only `parseCsvRows` (`identity/returned.ts`) is reused. |
| `SelectionSet` is stored by element GlobalId and read by older viewers and the tour as element sets | Issue sets get their own store (section 6). |
| Pins are drawn as SVG by `bcf/pins.ts` | 5,000 SVG pins are too slow. Field pins get a points layer (section 7). |
| The viewer has no user-defined property sets on elements; elements have read-only `<Pset>.<Prop>` | "Like geometries" is read as: same key form and same query language, so one filter habit serves both. |

## 2. Data model

| Datum | Where | BCF round trip |
| --- | --- | --- |
| Type | `topicType` (BCF). Seeds `RFI`, `Punch`, `Inspection`, `Work order` appended to `DEFAULT_TYPES` and written to the extensions | Native |
| Status, priority, due date, labels | BCF, as today | Native |
| Level | side file `field.level` `{ name, storeyGuid?, elevation?, source }` | Side file; also label `Level=<name>` |
| Property sets | side file `field.psets` `{ <Set>: { <Prop>: value } }` | Side file; props with `label: true` also as labels `<Prop>=<value>` |
| Import identity | side file `field.source`, `field.externalId` | Side file |
| Anchor record | side file `field.anchor` `{ how, tag?, property?, tier?, candidates? }`; the point is `pin` | Side file |
| Templates | `localStorage` `xray.field.templates` (all models) and `xray-field.json` at the root of the bcfzip | Our own file |

Rules:

- The side file (`xray-markup.json`, `SIDECAR_VERSION` stays 1: the block is optional) is the authority. Labels are a copy for other tools. On reading a file without the side file, a label `Level=...` or `<Prop>=...` whose `<Prop>` is in a known template fills the block; other labels stay labels. Mirror labels are rewritten on export, never stored on the topic.
- Level stores the storey GlobalId and name, never the storey index (indices change on reconversion).
- `field` is absent on ordinary issues. Every reader treats absent as empty.
- Property values are `string | number | boolean`; dates are ISO text. Set and property names may not contain a dot or a quote.

### Privacy and ledger

- Author: an imported or bulk-made topic gets `creationAuthor` = the configured author or `unknown`, exactly as today. No file column sets it.
- A column mapped to `person` (assignee, inspector, raised by) is dropped unless the dialog's "Keep people's names" is ticked. Default off. The role belongs in a property such as `Crew`.
- A property is private when its definition says `private: true`; kind `person` is private by default. Private values are never written to the console, the ledger or a label, and go into an exported side file only when "Include private properties" is ticked in the export.
- Ledger: one event per import (`issue.import`) and one per bulk create (`issue.bulkCreate`) with the source name, format, counts and the tag property names. No per-row events (5,000 rows must not fill the 20,000-event cap), no titles, no values. Single edits use the existing `issue.update` with `change: 'field'` and the changed property names only.

## 3. Level

Derived when the issue is made or its pin moves, in this order; the first that gives a value wins:

1. `manual`: the user chose it. Never overwritten.
2. `import`: the file has a level column. The text is matched to a storey name after normalisation (case, spaces, a leading `level`/`lvl`/`l`, leading zeros of a number). A match gives the storey; no match keeps the text, without `storeyGuid`, and the row is counted under "level not in model".
3. `element`: the storey of the anchor element.
4. `z`: the highest storey whose elevation is at most the pin height plus 0.3 m; below the lowest storey gives the lowest. Storey elevations and the pin are compared in the same frame (piece A checks which one `StoreyRecord.elevation` is in, with fzk-haus).

A model without storeys gives no level. The level is editable in the issue detail (storey list plus free text).

## 4. Import

BCF import is unchanged. New: CSV and JSON, from the Issues panel ("Import list") or by dropping a `.csv` / `.json` whose content is recognised as an issue list.

### 4.1 Formats and limits

- CSV: RFC 4180, `,` or `;`, UTF-8 with or without BOM, first row is the header (`parseCsvRows`).
- JSON: an array of objects, or `{ "issues": [...] }`. Nested objects become dotted columns (`psets.Field.Specialty`, `position.x`). `psets.<Set>.<Prop>` maps itself.
- Limits: 10 MB and 20,000 rows per file; over that the import stops before anything changes and says so. 200 columns. A cell is cut to 2,000 characters (description) or 200 (everything else).
- Work is done in slices of 2,000 rows with a yield to the browser between slices and a progress line. Topics are adopted in one call, so the list and the pins are rebuilt once.

### 4.2 Column mapping

A dialog with one line per column: header, three sample values, target (dropdown), confidence. Auto-detection (`importMap.ts`) scores each header against synonyms and checks a sample of 50 values:

| Target | Header synonyms (case and punctuation ignored) | Value check |
| --- | --- | --- |
| `externalId` | id, no, number, ref, item, wo, rfi no | at least 95 % distinct |
| `title` | title, subject, summary, name | text |
| `type`, `status`, `priority` | the word itself, category, state | few distinct values |
| `tag` | tag, equipment, asset, mark, element, component, kks, line no | short, has letters and digits |
| `globalId` | guid, globalid, ifcguid | 22 characters of the IFC alphabet |
| `x`, `y`, `z` / `lat`, `lon` | x, easting / y, northing / z, elev / lat, lon, lng | numeric; lat and lon in range |
| `level` | level, storey, floor | matches a storey name |
| `person` | assignee, assigned to, owner, inspector, raised by, author | (never sampled into the log) |
| pset prop | a header equal to a property of a template | |

Any unmapped column defaults to a property in the chosen template set (default set name `Field`), so nothing is lost; the user can set it to `ignore`. The mapping is remembered per `source` name. A header whose target has confidence under 0.6 is shown as "check".

Also in the dialog: source name, default type, frame of x, y, z (IFC project coordinates by default, or viewer), unit (m, mm, ft), and the tag property choice (4.4).

### 4.3 Dedupe on re-import

- Key: `source` + `externalId`, both trimmed and case-folded. `source` defaults to the file name without extension and a trailing date or version (`punch-2026-12-01` -> `punch`).
- Existing topic with the key: updated in place. Imported fields overwrite imported fields. Kept: guid, pin number, comments, viewpoints, a level with source `manual`, a pin with `anchor.how: 'manual'`, and the status unless "Update status from file" is ticked.
- The same key twice in one file: the first row wins, the others are counted as "duplicates in file" and listed as errors with their row numbers.
- Topics of the source that the file no longer has are counted ("not in file") and never deleted.
- No external id column: every row creates an issue. The dialog warns that a second import will double the list and offers "Replace the issues of this source" (deletes those without comments, after a confirmation with the count).

### 4.4 Anchoring by tag when the property is not known

`tagIndex.ts`, pure. The scan is driven by the tags of the import, not by an index of the model, so memory is bounded by the rows.

1. Normalise every distinct tag of the import into up to three keys and put them in one `Map<key, tagIndex>`:
   - `exact`: trimmed, upper case, inner runs of white space to one space.
   - `loose`: `exact` with spaces, `-`, `_`, `/`, `.` removed.
   - `zeros`: `loose` with leading zeros of each digit run removed (`P-0101A` -> `P101A`). Off by default: in many plants `P-0101` and `P-101` are two pumps.
2. One pass over the elements. For each element: `name`, `Attr.Tag` and every string or integer value in `props`. Each value is normalised the same way and looked up in the map. A value with separators (space, `,`, `;`, `|`) is also split into at most 6 tokens, looked up as tier `token` (catches `PUMP P-101A`). A hit records `tag -> property -> element ids` (at most 8 ids kept, the count goes on).
3. Per property, count: tags with exactly one element where that element matches no other tag (`oneToOne`), tags with 2 or more elements (`ambiguous`), hits per tier, coverage = `oneToOne` / distinct tags.
4. Rank by `oneToOne - 0.5 * ambiguous`. Suggest the top property when its coverage is at least 0.5 and its score at least twice the next; otherwise suggest nothing.
5. The dialog lists the candidates (property, one-to-one, ambiguous, coverage, three examples `tag -> element name`) with check boxes and order arrows. The user confirms one or more properties in priority order. Nothing is anchored by a property the user did not confirm. A column mapped to `globalId` skips all of this for its rows.
6. Per row, with the confirmed properties in order and the allowed tiers in order `exact`, `loose`, `zeros`, `token`:
   - one element: pin at its bounds centre, `elementGuid`, `anchor.how: 'tag'`;
   - 2 or more elements and the row has coordinates: the candidate whose bounds centre is nearest, if within 5 m and nearer than the second by a factor of 2: `'tag+xyz'`;
   - 2 or more otherwise: `ambiguous`, candidates kept on the anchor (at most 8), then the fallback below; the issue detail shows "Choose the element" with the candidates;
   - none: the fallback below.
7. Fallback: x, y, z (converted by unit and frame) gives `'xyz'`; else lat and lon through `Georef` (`enuOf`, `enuToViewer`; height from an elevation column, else the level's storey elevation plus 1 m, else the middle of the model) gives `'latlon'`; else `'none'`: the issue is made without a pin and shown as "Unplaced". A point more than 500 m outside the model bounds is an error for that row ("coordinates outside the model: check unit and frame").

Cost and budgets (asserted in `field-tag-index.test.ts` on synthetic data, laptop numbers with a 5x allowance in CI):

| Case | Lookups | Budget |
| --- | --- | --- |
| 5,000 elements x 26 values, 5,000 tags | about 0.5 million | 40 ms |
| 50,000 elements x 26 values, 5,000 tags | about 5 million | 300 ms, in slices of 5,000 elements (no slice over 40 ms) |
| Memory | key map of at most 3 x rows entries, hits of at most 8 ids per tag and property | under 10 MB at 20,000 rows |
| Whole import of 5,000 rows (parse, scan, plan, adopt, first paint of list and pins) | | under 2 s on the 50,000-element model |

The scan runs once per import dialog and again only when the tiers change.

### 4.5 Known limit: the tag property may not be loaded

Properties beyond the 24 kept per element are not in memory, so a tag held in a custom property set can be invisible to the scan.
Decision (owner review): the IFC text scan is in this build (piece B, `stepTagSource.ts`), because "the property carrying the ID is
not known" is the core of the request. When the model came from an IFC file whose bytes are still available (the source the IFC save
uses, `src/ifcsave/source.ts`), a second `TagSource` scans the STEP text once with the existing scanner (`ifcsave/stepText`,
`stepScan`, `stepIndex`): every `IFCPROPERTYSINGLEVALUE` whose label/identifier/text value normalises to a key of the import's tag map,
then `IFCPROPERTYSET` -> `IFCRELDEFINESBYPROPERTIES` (and type objects through `IFCRELDEFINESBYTYPE`) -> element express ids -> GlobalIds.
It yields candidates as `<Pset>.<Prop>` exactly like the in-memory scan, and the two candidate lists are merged (same key: hits summed
without double counting). Bounded: one linear pass over the text in slices (yield to the UI), memory bounded by the tag map and the
hits; budget 2 s for a 100 MB file. GLB-packed models have no bytes: the dialog then shows the 24-property note.

### 4.6 Console log

Printed once per import by `importLog.ts` from the `ImportReport`, also returned to the caller and kept as `fieldIssues.lastImport` for the smoke test. Exact form:

```
console.group('[field-import] punch.csv: 5012 rows, 4321 created, 540 updated, 12 errors (310 ms)')
console.log('source "punch", format csv')
console.log('anchored by tag: 3890 (Attr.Tag 3701, Pset_Mark.Mark 189; exact 3600, loose 280, zeros 0, token 10)')
console.log('ambiguous tag: 74 (chosen by x,y,z 31, left ambiguous 43)')
console.log('placed by x,y,z: 610')
console.log('placed by lat/lon: 205')
console.log('unplaced: 148')
console.log('duplicates updated: 540, duplicates in file: 9, not in file: 22')
console.log('level: from element 3890, from z 700, from file 240, none 182')
console.log('time: parse 40 ms, scan 120 ms, plan 60 ms, adopt 90 ms')
console.table(errors)      // row, column, problem          only when there are errors; first 200, then a line '... and N more'
console.table(unmatched)   // row, externalId, tag, placed, reason, candidates    same cap
console.groupEnd()
```

It prints row numbers, external ids, tags, property names and counts. It never prints a title, a description, a cell of a `person` column, an author, or any property value. `problem` and `reason` are fixed phrases with no cell content except the tag. A cancelled import prints one line: `[field-import] punch.csv: cancelled, nothing changed`.

## 5. Create online

- Quick create (button in the Issues panel, and the context menu of an element): type, title, level (prefilled by section 3), template (the last used for that type), the template's properties as inputs. The pin is the bounds centre of the selected element, or a click on the model. A snapshot and viewpoint are captured, as for any single new issue.
- Bulk create on selection: one issue per selected element, anchored, with a title template (`{type}: {tag}` with `{name}`, `{class}`, `{level}` available) and one set of property values for all. A property with `fromElement` takes its value per element (`Specialty` from `XR_Trade.Code`). No snapshots. A confirmation with the count above 50; a limit of 2,000 per action. "Skip elements that already have an open issue of this type" is on by default.
- Templates editor: a small dialog (name, properties with kind, options, private, label). One built-in template `Field`: Specialty (choice, label, from `XR_Trade.Code`), Area (choice, label), Crew (text), Due (date), Reference (text). Import and export as `xray-field-templates` JSON.

## 6. Filters and issue search sets

`issueTable.ts` gives the issues as a `QueryTable`, so `src/query` (parser, compiler, `conditionsText`) is used unchanged.

Columns: `type`, `status`, `priority`, `title`, `number`, `guid`, `level`, `levelElevation`, `due`, `created`, `modified`, `labels`, `source`, `externalId`, `tag`, `placed` (`tag`, `tag+xyz`, `xyz`, `latlon`, `manual`, `none`), `ambiguous`, `open`, `x`, `y`, `z` (IFC project coordinates of the pin), every `<Set>.<Prop>`, and `element.<column>` for any column of the element table of the anchor (`element.class`, `element.storey`). A bare property name that is unique across the sets resolves to it, so `Specialty = 'Electrical' AND Area IN ('North', 'Pit')` works.

- Filter bar in the Issues panel: chips for type, status, level, and one chip per property of the templates in use (Specialty and Area first). A chip opens the distinct values with counts. The bar compiles to query text (`filterQuery`), shown and editable under "Query".
- "Save as set" stores an `IssueSet` (`kind: 'issue-criteria'`, query, last guids) under `xray.issueSets.<modelName>`, apart from element sets. They are re-evaluated when issues change (debounced 200 ms).
- Sets view: a second group "Issue sets" under the element sets, with a pin badge. Activating one opens the Issues panel with that filter. Its menu has "Select anchored elements", which can then be saved as an ordinary element set.
- The existing criteria editor is bound to `ModelTable`. Piece C gives it a table interface (columns and kinds) so it can edit an issue query too; until then the issue set editor is the query box with the live count.
- List grouping: none, type, status, level (by elevation, "No level" last), or any property. Group headers show counts and collapse. Rows are virtualised over 300.
- "Select anchored elements" on the current filter selects and frames the elements of the visible issues.

## 7. Visual

- `fieldPins.ts`: one `THREE.Points` object for all pinned issues in scope: positions and colours in two buffers, a round sprite of constant screen size, drawn twice (depth-tested at full strength, then without depth test at 0.3 alpha so a pin behind a wall can still be found). Changing the filter or colouring rewrites the colour buffer only.
- Picking: on pointer move and click, pins are projected and the nearest within 12 px wins; a click opens the issue. Only the hovered and the open issue get a label; the open issue keeps the existing SVG pin and markup.
- `bcf/pins.ts` draws through a new hook `bcf.pinFilter(topic)`; the field plugin returns false for topics the points layer draws, so no pin is drawn twice. With fewer than 200 pins and no filter the old pins are kept as they are.
- Colour by type (default), status, level or a chosen property. The 8 most frequent values get the 8 colours of the fixed palette in `fieldStyle.ts`, the rest "Other", missing "None" (grey). The legend sits in the Issues panel and as a small overlay; a click on an entry hides its pins and rows.
- Filtered-out issues: their pins are hidden (toggle "Dim instead": 0.15 alpha).
- Budgets: 20,000 pins in one draw call; colour rewrite under 10 ms; pick under 4 ms; no per-frame work when the camera is still.

## 8. Modules

New files in `web/src/issues/` unless said otherwise. Pure means no DOM and no three.js.

| File | Exports | Pure |
| --- | --- | --- |
| `fieldTypes.ts` | the contract | types |
| `fieldModel.ts` | `SEED_TYPES`, `BUILTIN_TEMPLATES`, `fieldOf`, `setProp`, `cleanField`, `mirrorLabels`, `fieldFromLabels`, `validName` | yes |
| `fieldLevel.ts` | `levelOfElement`, `levelOfZ`, `levelOfText`, `deriveLevel` | yes |
| `fieldStore.ts` | `loadTemplates`, `saveTemplates`, `parseTemplateFile`, `loadIssueSets`, `saveIssueSets` (over `StorageLike`) | yes |
| `issueTable.ts` | `issueTable(topics, model)`, `ISSUE_COLUMNS` | yes |
| `fieldFilter.ts` | `filterQuery`, `applyFilter`, `groupIssues`, `anchoredElements` | yes |
| `fieldStyle.ts` | `PALETTE`, `pinStyle(topics, by, hidden)` | yes |
| `importParse.ts` | `parseIssueCsv`, `parseIssueJson`, `sniffIssueList`, limits | yes |
| `importMap.ts` | `detectMapping`, `SYNONYMS`, `sourceNameOf` | yes |
| `tagIndex.ts` | `normaliseTag`, `scanTags` (async, sliced), `rankCandidates`, `modelTagSource` | yes |
| `importPlan.ts` | `planImport(parsed, options, scan, ctx)`, `dedupeKey`, `toViewerPoint` | yes |
| `importLog.ts` | `reportOf(plan, ...)`, `logImport(report, console)` | yes (console passed in) |
| `fieldCreate.ts` | `quickTopic`, `bulkTopics`, `titleOf` | yes |
| `importUi.ts` | `createImportDialog(host): FieldImportPort` | DOM |
| `fieldPanel.ts` | filter bar, grouping, legend, quick and bulk create forms, templates dialog | DOM |
| `fieldPins.ts` | `FieldPinLayer` (`set`, `style`, `pick`, `dispose`) | three.js |
| `plugins/fieldIssues.ts` | the plugin: builds `FieldHost`, wires panel, pins, import, drop, sets view | wiring |

Seams into existing code, all small: `BcfTopic.field` and the side file read and write (`bcf/model.ts`, `sidecar.ts`, `write.ts`, `parse.ts`); `DEFAULT_TYPES` and `pinFilter` (`bcf/controller.ts`, `pins.ts`); one mount slot in `issues/ui.ts` above the list and a `filter: (t) => boolean` on `IssuesController.visibleIssues`; one group in `ui/setsView.ts`. `plugins/issues.ts` gets no new code: the field plugin installs after it and asks it for the controller.

## 9. Build pieces

Three pieces in parallel. All compile against `fieldTypes.ts`, which none of them edits. B and C use `FieldTopic` and `FieldHost`, so they do not wait for A.

| Piece | Owns (new) | Edits (existing) | Tests |
| --- | --- | --- | --- |
| A. Model, level, query | `fieldModel.ts`, `fieldLevel.ts`, `fieldStore.ts`, `issueTable.ts`, `fieldFilter.ts`, `fieldStyle.ts` | `bcf/model.ts`, `bcf/sidecar.ts`, `bcf/write.ts`, `bcf/parse.ts` | `field-model.test.ts`, `field-level.test.ts`, `field-store.test.ts`, `field-issue-table.test.ts`, `field-filter.test.ts`, `field-style.test.ts`, `field-bcf-roundtrip.test.ts` (2.1 and 3.0, with and without the side file, private left out) |
| B. Import | `importParse.ts`, `importMap.ts`, `tagIndex.ts`, `stepTagSource.ts`, `importPlan.ts`, `importLog.ts`, `importUi.ts` | none | `field-import-parse.test.ts`, `field-import-map.test.ts`, `field-tag-index.test.ts` (tiers, ambiguity, ranking, budgets), `field-import-plan.test.ts` (dedupe, fallbacks, lat/lon, units), `field-import-log.test.ts` (exact lines, no private value, no person) |
| C. Panel, pins, plugin | `fieldCreate.ts`, `fieldPanel.ts` (with Export filtered list as CSV), `fieldPins.ts`, `plugins/fieldIssues.ts` | `bcf/controller.ts`, `bcf/pins.ts`, `issues/ui.ts`, `issues/controller.ts`, `ui/setsView.ts`, `plugins/index.ts`, `ledger` event kinds | `field-create.test.ts`, `field-pins-pick.test.ts`, `field-ledger.test.ts` (privacy check passes on both events) |

Until A lands, B uses its own two-line level stub behind `ctx.level` and C a stub table; the joining commit removes both. Join order: A, B, C.

Smokes (`web/bench`): `smoke-field-import.mjs` (synth5k plus a generated 5,000-row CSV: mapping auto-detected, tag property suggested, counts in `lastImport` equal the generator's truth, console group captured and checked for the lines and for the absence of the planted person name, re-import updates and creates nothing, time under budget); `smoke-field-filter.mjs` (filter by Specialty and Area, save as issue set, group by level, colour by property, legend hide, select anchored elements, quick create, bulk create on 20 elements, BCF export and re-open keeps level and properties). Fixtures: `tests/fixtures/field/punch-small.csv`, `punch-small.json`, and a generator `tests/field-helpers.ts`.

Issue detail and pins (added after the owner's review): the detail edits the description and the type (a new type joins `extensions.topicTypes`), shows a type badge with the pin colour on each list row, and a Properties block with every set of the issue as key : value rows (`propsModel.ts` pure, `propsUi.ts` DOM): typed edit, add, delete, rename and delete of a set, a private flag per property (written as `private: true` into the template of its set, so the one privacy rule stays), and `Set property on N issues` for issues picked with ctrl or shift click. The colouring and the legend sit in an always-visible Pins row; pin rules (`pinRules.ts`, `FieldState.rules`) hide, show or keep only the pins that match a query, set by the operators of `pinOps.ts`.

Later, not in this build: an Excel reader; the filtered list in the PDF report; `field` on agent proposals; areas derived from spaces or zones instead of typed.

## 10. Open questions for the owner

1. Is "area" a typed property, or should it come from model zones or a grid when the model has them? Built as a property; derivation can fill it later through `fromElement`.
2. Should a re-import ever close issues that left the file? Built as: never, only counted.
3. Are tags unique per model or per discipline file? If per file, a class or file filter in the tag dialog is the next addition.
