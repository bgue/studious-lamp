# Appendix C. File formats

What the viewer reads, what it writes, and what each file is for. Format names such as `xray-views/1` are written inside the file
as `"schema"`. The number after the slash is the version. The viewer reads its own version. For a newer major version (for example
`xray-views/2`) it stops with a message and does not guess.

## Models

| Format | Read | Write | Notes |
| --- | --- | --- | --- |
| IFC (`.ifc`) | yes | yes, with **Save IFC** (a copy of your file with added data) | IFC2X3 and IFC4 are well tried. IFC4X3 beyond the sample files is untested. |
| IFC zip (`.ifczip`) | yes | no | Read like an IFC. |
| glb (`.glb`) | yes | yes, **Save cleaned model** | Y up, metres, one node per element. |
| Model sidecar (`.json`, `xray-model/1`) | yes | with a converted glb | Next to a glb with the same base name. Holds classes, storeys, properties and relations. Without it, classes are guessed from node names. |
| USDZ | no | yes | Export for AR Quick Look on iPhone and iPad (chapter 31). |

Several IFC files are **federated**: read as one model. Storeys with the same name and elevation (within 1 cm) are merged. An
element with the same GlobalId, class and bounds as an earlier one is skipped. The same GlobalId with a different shape is
renamed `<GlobalId>~<n>`. IFC and glb cannot be mixed in one opening. Only what the reader can mesh is shown (see appendix F).

`Save IFC` writes a block, marked by two comment lines, with the classification, the classification facets (`XR_` property sets, if you tick
**Include classification facets**), review marks and 4D values. It replaces its own
block on the next save and never edits what was in the file. Reviewer names go in only if you tick the box that asks for them.

## Issues and drawings

| Format | Read | Write | Notes |
| --- | --- | --- | --- |
| BCF zip (`.bcf`, `.bcfzip`) | BCF 2.0, 2.1, 3.0 | BCF 2.1 (default), 3.0 | Issues with camera, selected, hidden and coloured elements, clip planes and a picture. Drawings go in a side file inside each issue, which other tools ignore. |
| PDF (`.pdf`) | yes | yes, a marked-up copy | A drawing set: one sheet per page. Drawings are written as real PDF annotations. Encrypted PDFs are not supported. |
| Drawings of a view (`xray-markup-set/1`) | yes | yes | The file of drawings. The format name is the old one and stays, so older files keep working. Also embedded in a PDF report so it can be read back. |
| Issue report | no | PDF and CSV | For a meeting. |

## Point clouds

| Format | Read | Notes |
| --- | --- | --- |
| LAS 1.0 to 1.4 | yes | Not compressed. Point formats 0 to 10. |
| LAZ | no | The viewer says to convert it with PDAL or LAStools. |
| E57 | yes | The standard bit-pack codec only. No images. Several scans are merged. |
| PLY | yes | ASCII, binary little and big endian. |
| PCD | yes | ASCII, binary, binary compressed. |
| XYZ, TXT | yes | Text. `x y z`, optionally with intensity or colour. |
| PTS | yes | The first line is the point count. |

The kind of file is taken from its first bytes, so a wrongly named file still opens. One cloud at a time. The default budget is
3,000,000 points drawn.

## Schedules (4D)

| Format | Read | Write | Notes |
| --- | --- | --- | --- |
| Primavera P6 export (`.xer`) | yes | no | The schedule. One at a time. |
| Microsoft Project XML (MSPDI, `.xml`) | yes | no | A schedule. Found by content, so a name is not needed. Activity ID: the custom field "Activity ID", else the WBS code, else the outline number, else the UID (28.1A). |
| Schedule table (`.csv`) | yes | no | A schedule from a spreadsheet: id, name, start and finish columns, comma or semicolon, UTF-8 or Windows-1252. A `.csv` that is not a schedule is not taken for one. |
| IFC work schedule (`IfcWorkSchedule`, `IfcTask`, `IfcTaskTime`) | yes | yes | Read from the model with **Use the schedule in the model** (IFC4 and IFC4X3); written by Save IFC with the 4D box on. |
| Baseline | yes | no | Any of the three schedule file formats, set with **Baseline** in the Schedule section, matched by activity ID. |
| 4D configuration (`.4d.json`, `xray-4d-config/1`) | yes | yes | How activity codes, user fields and WBS levels map to location, trade and zone. Dropping one on the viewer loads it as a configuration. |
| Storyboard (`.pdf`) | no | yes, **Storyboard PDF** or `xray-4d storyboard` | Still frames of the film with date, week, running work and the legend (27A.2). It is a picture book, not a file you can read back. |
| 4D plan (`xray-4d-plan/1`) | `xray-4d`, packed pages | `xray-4d plan` | What each element does at each date. Used by the player and by `xray-4d`. It also ends in `.4d.json`, like the configuration. The `schema` field tells them apart. |
| LinkML dataset (JSON) | yes | yes | Assignments, activity links and ties, with their review state. See below. |
| IFC 4D (`Xray_4D`, `IfcTask`) | yes | yes | Accepted values inside an IFC copy. |

### The LinkML dataset

The schema is `schema/linkml/xray_4d.yaml`. Two files are made from it: `xray_4d.sql` (SQL tables) and `xray_4d.schema.json`
(JSON Schema). `links.json`, which the viewer writes, validates against the JSON Schema.

- An activity is identified by its Activity ID (the P6 `task_code`, or the ID rule of the format, 28.1A). An element is identified by its IFC GlobalId. A new XER or a re-exported IFC keeps every assignment and link.
- Rows have a status: `proposed`, `accepted`, `rejected` or `superseded`. Only accepted rows drive the 4D plan and go into the IFC.
- Schedule dates have no time zone (as P6 writes them). Record times (`created_at`, `reviewed_at`) have one.
- `reviewed_by` is personal data. It stays in the dataset. It is never in a link or a packed page, and goes into the IFC only if you ask.

The 4D configuration may hold `temporaryWorks` rules (scaffold, falsework, formwork; chapter 27A) and film style choices such as the finale and
a saved view for each storey. Both are optional: older files work as before.

## Changelog and What's new

`CHANGELOG.md`, at the root of the source, lists what changed in each release, newest first, with a heading `vN - date` for each. It is plain
text. The viewer carries it inside the page, shows the newest release once (3.6), and does not read it from anywhere else. A section named
"Unreleased" holds changes not yet released and is never shown.

## Looks, views and sharing

| Format | Schema | Made by | Holds |
| --- | --- | --- | --- |
| Parameters | `xray-params/1` | **Export / import**, **Export JSON** | All settings. A partial file is fine. |
| Presets | `xray-presets/1` | **Presets** drawer | One or more looks. |
| Views | `xray-views/1` | **Views** tab, **Export** | Views with their thumbnails. A bare list of views is read as version 1. |
| One shared view | `xray-view/1` | **Copy link** | One view, inside a link. |
| Fly-throughs | `xray-flythroughs/1` | Fly-through section, **Export file** | Keyframes, timing, captions. |
| Animation script | `.xrayanim` | **Script** tab, **Export** | Plain text, the script itself. A `.txt` is read too. |
| Sets | `xray-sets/1` | **Sets** tab, **Export** | Fixed sets, and query sets with their query. |
| Shortcuts | `xray-keymap/1` | Shortcut editor, **Export JSON** | Your key changes. |
| Class styles | `xray-config/1` (`xray.config.json`) | By hand, for an installation | Per-class opacity and colour. |
| Classification schema | `xray-classification-schema/1` | By hand | The list of allowed disciplines. |
| Classification review log | `xray-classification-review/1` | Classification tab | Who confirmed what. Contains reviewer names. |
| Classification manifest | `xray-classification-manifest/1` (JSON), or Markdown | Classification tab and review walk, **Export manifest...** | Counts and review actions of one model. No names unless you tick the box. |
| Activity ledger | `xray-activity-ledger/1` (JSON Lines, `*.xray-ledger.jsonl`) | **Export ledger…** (review walk History, Classification tab, Models ⋯ menu) | What was done to a model set, in order, with a sha256 hash chain. Replayable (chapter 18C). No names unless you tick the box. |
| Field AR site | `xray-xr-site/1` | **Export site** | Point pairs and the registration (chapter 31). |
| Field AR notes | `xray-xr-notes/1` | **Download notes** | Snapshots with head poses. |
| Cleanup report | `xray-cleanup/1` | **Export report** | Elements the cleanup found and why. |
| Revision report | CSV | Revision walk, **Report** | One row per changed element with the verdict. |
| Video | MP4, WebM, PNG sequence | **Rec**, **Record** | Fly-throughs, scripts, 4D films. |

### Version rules

- A reader accepts its own version. A newer major version is refused with a message.
- Unknown fields are dropped. A missing id, time, up vector or field of view is filled in.
- An entry that cannot be read (a view with no name or camera) is skipped and listed. It is never skipped silently.

## The classification review log and manifest

The review log `xray-classification-review/1` is a list of commits. Each commit has `id`, `author`, `time`, `note`, `modelName`,
`modelFingerprint`, `schemaEdition` and `changes`, a list of `{ globalId, before, after, action, comment?, unsure?, via? }` for the
classification (`before` and `after` hold `discipline`, `subDiscipline`, `division`, `source` and `confidence`). Two optional parts
were added without a new version, and a reader that does not know them skips them:

- `via` on a change: `runner-up` (key 2) or `candidate` (keys 3 to 9), for a correction that was picked from the numbered candidates.
- `facetChanges` on a commit: the confirmations and corrections of facets in the review walk, each `{ globalId, facet, before, after,
  action, comment?, unsure?, via? }`. `facet` is `Trade`, `Placement`, `Material`, `Phase`, `Orientation`, `ClassRepair` or one of
  the five concrete sets. `before` and `after` hold `code`, `source` and `confidence`; a decided facet has `after.source` `human`.

The review log did not change in this version: no field was added to a commit. Each commit is also turned into **decision events** for
the per-element store, which the browser keeps (and a later activity ledger will replay). A list of events is
`{ schema: "xray-classification-decisions/1", exportedAt, events }`; there is no button for it yet. Each event is
`{ id, time, action, element, gid, file, facet?, signature?, before, after, schema, note?, reviewer?, commitId?, unsure?, via?, migrated? }`:

| Field | Meaning |
| --- | --- |
| `id` | `<commit id>/<GlobalId>` or `<commit id>/<GlobalId>/<facet>`; the same commit gives the same ids |
| `action` | `confirm`, `correct`, `candidate` (a runner-up or numbered candidate), `unsure` or `revert` |
| `element`, `gid`, `file` | `<GlobalId>\|<file name in lower case>`; the GlobalId; `{ name, hash? }` (`hash` is the size and first and last 64 KB of the file) |
| `facet` | absent for the classification; `Trade`, `Placement`... for a facet decision |
| `signature` | `{ v, a, p, st, g? }`: hashes of the attributes and the common properties, the storey, and 11 numbers of size, shape and position |
| `before`, `after` | as in a change (`discipline`, `subDiscipline`, `division`, `source`, `confidence`), or `code`, `source`, `confidence` for a facet |
| `schema` | `{ id, version, hash? }` of the classification schema |
| `reviewer` | only when the export asks for names; never otherwise |
| `migrated` | `true` for an event made from a log that was kept before the store existed |

A saved IFC is read back as decisions: `XR_Classification.Source` of *confirmed*, *corrected* or *human*, and `XR_<Facet>.Source` of *human*,
with `Xray_Review.ReviewedAt` as the time. The loader reads the `XR_` sets and `Xray_Review` in every property mode except none, and they do
not count toward the 24 properties of the hover info.

The manifest `xray-classification-manifest/1` is a summary and is not read back. Its fields:

| Field | Holds |
| --- | --- |
| `schema`, `exportedAt` | The format id and the time of the export |
| `model` | `name` (the file name) and `reviewFingerprint` |
| `classifier` | `schema` (`id`, `title`, `version`, `edition`), `provider`, `modelIds`, `decisionMode`, `rulesMode`, `minConfidence`, `calibration`, `facetsOn`, `concreteOn` |
| `classification` | `total`, `bySource` (`rule`, `model`, `human`), `bySourceDetail`, `byCode` (the most frequent), `byConfidenceBand`, `needsReview` |
| `facets` | The same counts for all facets, and `byFacet` with one set of counts for each facet |
| `review` | `commits`, `reviewers` (a number), `firstDecision`, `lastDecision`, `actions` and `matrix` |
| `review.actions` | `confirmed`, `corrected`, `runnerUp`, `candidate`, `unsure`, `facetConfirmed`, `facetCorrected`, `commitsReverted`, `skippedThisSession`, `undoneThisSession` |
| `review.matrix` | `classification` (`from`, `to`, `count`), `facets` (`facet`, `from`, `to`, `count`), `truncated` |
| `options` | What was switched on: `perElement`, `reviewerNames`, `topN` |
| `corrections` | Only with **List the corrections element by element**: one row for each human correction and changed part |
| `reviewerNames` | Only with **Include reviewer names**; the rows then also carry `reviewer` |
| `ledger` | When an activity ledger exists: `schema`, `events` (its event count), `head` (sha256 of its last line), `modelSetId` |

The ledger `xray-activity-ledger/1` is JSON Lines: line 1 is the header, every other line is one event, oldest first. It is read back by
**Replay ledger…**. Header fields:

| Field | Holds |
| --- | --- |
| `schema`, `created`, `viewer` | The format id, the time, and `version`, `release`, `commit` of the viewer (`release` and `commit` are `null` when the build does not know them) |
| `modelSet`, `modelSetId` | Per file: `file`, `sha256`, `bytes`, `schema`, `elements`. The id is the sha256 of the sorted file hashes |
| `settings` | `params` (the parameters document without camera, keys and the user's hides and pins) and `classify` (the classifier settings, no keys, URLs without credentials) |
| `configHash` | `null` until the configuration work lands |
| `filter` | Only on a partial export: `kind` (`classification` or `range`), `from`, `to`, `dropped` (events left out) |

Event fields: `seq` (from 1), `t` (ISO time), `kind`, `target` (`gid`, `file` = sha256 of the source file), `sig` (the element signature:
`a:<hash>|p:<hash or ->|s:<storey>@<elevation or ->|g:<11 numbers>`), `data` (depends on the kind) and `prev` (sha256 of the previous line; for
the first event, of the header line). A reader checks `seq` and `prev` line by line; the first line that does not fit is the first bad line.
Kinds: `model.load`, `model.add`, `model.remove`, `settings.change`, `classify.run`, `facets.run`, `review.confirm`, `review.correct`,
`review.candidate`, `review.unsure`, `review.revert`, `review.commit`, `review.import`, `cleanup.apply`, `cleanup.revert`,
`selection.set.save`, `issue.create`, `issue.update`, `issue.import`, `issue.bulkCreate`, `view.save`, `fourd.link`, `fourd.plan`, `save.ifc`, `export.cleaned-ifc`,
`export.manifest`, `export.concrete`, `import.rebar-mapping`, `replay`. A `classify.run` holds `results` as rows `[gid, discipline, confidence, sub, confidence, division,
confidence, buildingElement, source, needsReview, unsure, rationale, model, section]` unless there are more than 20,000 (then `resultsStored`
is `false`). The manifest's `ledger` field has `schema`, `events`, `head` and `modelSetId`.

Source groups: *rule* is the rules, a measurement or an IFC value; *model* is the decision model and its cache; *human* is a
confirmation, a correction or a manual choice. Counts of actions cover decisions that stand: a reverted commit and its reversal are
left out. Skips and undone items are not in the log, so `skippedThisSession` and `undoneThisSession` count the session that made the
export. The manifest never holds an API key, a token or an endpoint, and no names unless you tick the box.

## EPD library and `XR_EPD`

The EPD links of 18A.5 have two files and one property set. None of them holds a name of a person.

**JSON, `xray-epd/1`**, from **Export JSON** (a bare list of entries is read too):

```json
{
  "schema": "xray-epd/1",
  "epds": [
    { "id": "S-P-01234", "programme": "EPD International (environdec)", "name": "Ready-mix concrete C30/37",
      "url": "https://example.org/epd", "declaredUnit": "m3", "gwpA1A3": 285, "validUntil": "2030-05-01", "note": "" }
  ],
  "links": {
    "materials": { "CONCRETE": "S-P-01234" },
    "sets": [ { "name": "Core walls", "epdId": "S-P-01234", "members": ["2O2Fr$t4X7Zf8NOew3FLOH"] } ],
    "elements": { "0YvctVUKr0kugbFTf53O9L": "S-P-01234" }
  }
}
```

`id` is required. `url` must start with `https://` or `http://`; `gwpA1A3` is a number; `validUntil` is `YYYY-MM-DD`. The other fields are text. A link
to an id that is not in `epds` is dropped on import. The classification JSON export (chapter 18) carries the same object as `epd` when the
library is not empty.

**CSV**, from **Export CSV** (library only): the header row `Id,Programme,Name,Url,DeclaredUnit,GwpA1A3,ValidUntil,Note`. On import the
header is matched ignoring case and punctuation, `,` or `;` separates, and a cell that starts with `=`, `+`, `-` or `@` is written with a
leading `'` so a spreadsheet shows it as text. An entry with the same `Id` replaces the one in the library.

**`XR_EPD`** is written by **Save IFC** with **Include classification facets**, on every element that has an EPD, whichever level it comes from.
It follows the rules of the other `XR_` sets: the name starts with `XR_`, values are typed (`IfcLabel` or `IfcText` for text, `IfcReal` for the GWP), and an empty
value is left out.

| Property | Holds |
| --- | --- |
| `Id`, `Programme`, `Name`, `Url`, `DeclaredUnit` | the fields of the EPD |
| `GwpA1A3` | kg CO2e per declared unit (`IfcReal`) |
| `ValidUntil`, `Note` | the date and the note |
| `Level` | `element`, `set` or `material`: where the link comes from |
| `Via` | for `material` the Material facet code, for `set` the name of the set; absent for `element` |

On opening, a model whose browser store holds no EPD data for it is read back from `XR_EPD` (loaded in every property mode except none): one library
entry per `Id`, a material link for `Level` `material`, a set for `set` and a per-element link for `element`. If the browser already holds
EPD data for the model, that stays and the file is not read.

## Element ids and the rebar manifest

`XR_Identity` is a property set written by Save IFC (**Include element ids**) and by **Export for rebar mapping…**. It is an identity set, not a
facet: it has no `Code`, `Confidence` or `NeedsReview`, and its name does not start with `Pset_`. Properties, all `IfcIdentifier` except where
noted: `Uid` (`XR1-` and 13 characters, with `-<4 characters>` when elements share a box, and `-2`, `-3` for true duplicates), `Scheme` (`IfcLabel`,
`xr-uid/1 bbox 10 mm`), `Bbox` (`IfcLabel`, the six cells), `ShapeKey` (`S1-` and 8 characters), `PreviousUid`, `DuplicateOf`, `ExportId` (the rebar
export only). Empty values are left out. The rules (`um`, `cell`, the 370 micrometre phase, the hash input `xr-uid/1|R|x0|y0|z0|x1|y1|z1`, SHA-256,
64 bits, Crockford base 32) are fixed forever for the scheme string `xr-uid/1`; `xr-shape/1` is the same for the shape key. The golden vectors are in
`docs/design/concrete-acceptance.md`.

The manifest `<name>.xray-concrete.json` has the format `xray-concrete-export/1`:

| Field | Content |
| --- | --- |
| `format`, `exportId`, `exportedAt`, `classificationScheme`, `ledgerHead` | Head. `exportId` is `XE1-` and 13 characters from the time and the ids. `ledgerHead` is the sha256 of the last ledger line. |
| `identity` | `scheme` (`xr-uid/1`), `resolutionMm`, `phaseUm` (370), `frame` (`ifc-project`), `shapeScheme`, `kernel` (`name`, `version` of the IFC reader) |
| `sources[]` | `file` (base name only), `sha256`, `schema`, `unitToMetre` |
| `elements[]` | `uid`, `baseUid`, `source` (index), `globalId`, `ifcClass`, `cells` (6 integers), `boxUm` (the exact box, 6 integers in micrometres), `shapeKey`, `signature`, `mark`, `role`, `duplicateOf`, `previousUid`; optional `level` and `reference` |
| `aggregates[]` | `globalId`, `source`, `children` (ids of the parts) |
| `warnings[]` | the pre-export findings that were confirmed |

The key of an element is (source file sha256, `uid`). No user name, machine name or absolute path is in the file. The returned CSV has the
header `Uid,DetailRef,ExportId` (more columns are ignored; `;` also separates). The parameters document has a section `identity` with
`resolution`.

## What no file ever holds

Parameters, views, presets, links and packed pages never hold API keys, tokens, reviewer names or pictures of elements.
See appendix G.

## Coordinates and units

glb and the sidecar use metres, Y up. IFC is Z up, and the viewer turns it. The model is shifted so that the middle of its bounds is
near the origin. The shift is stored as `originShift`. A camera in a packed page (`--camera`) is in this viewer frame, not in
IFC coordinates.
