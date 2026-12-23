# Issue import format: xray-issue-import/1

The Import issues dialog (Issues tab, or drop a `.csv` or `.json` on the viewer) and the operator `issues.import` read a list of issues from CSV or JSON. This page is the published format. Its machine-readable form is the JSON Schema `public/schemas/xray-issue-import-1.schema.json` (draft 2020-12, `$id` `urn:xray:schema:issue-import:1`; replace the host when you publish it under your own address). The dialog has **Format and schema...** (this reference), **Download schema** and **Download CSV template**; the same texts come from the operator:

```
xray run issues.importSchema --param format=json-schema --out schema.json
xray run issues.importSchema --param format=csv-template --out template.csv
xray run issues.importSchema --param format=markdown --out format.md
```

Code: `src/issues/importSchema.ts` (the field table, from which the schema, the template and the table below are made), `importValidate.ts` (the validator), `importParse.ts`, `importMap.ts`, `importPlan.ts`. Manual: section 15.3a.

## The fields

One table for JSON keys and CSV headers. Use the first column. The last column lists other header words the importer still recognises in a CSV, or in a JSON file that does not declare the format (case, spaces and punctuation are ignored: `Due Date`, `due_date` and `DUEDATE` are the same word).

<!-- fields:start -->
| Field | Type | Meaning | Other header words accepted |
| --- | --- | --- | --- |
| `externalId` | text or integer | Your own id of the issue. With the source name it is the dedupe key: a second import updates the issue instead of adding one. Without it every import adds the issue again. | `id` `no` `number` `ref` `item` `wo` `rfino` `rfinumber` `issueid` `issueno` `itemno` `itemid` `workorder` `workorderno` `punchno` `reference` `externalid` |
| `title` | text | The title (cut at 200 characters). Required in JSON; without one the issue is titled from its type and id. | `title` `subject` `summary` `name` `issue` `heading` |
| `type` | text | RFI, Punch, Inspection, Work order or any type of your project. Empty: the default type of the import (Punch). | `type` `category` `kind` `issuetype` |
| `status` | text | Open, In progress, Closed or a status of your project. Empty: Open. An issue that exists already keeps its status unless "Update status from file" is ticked. | `status` `state` |
| `priority` | text | For example Low, Medium, High. | `priority` `prio` `severity` `urgency` |
| `description` | text | Longer text (cut at 2,000 characters). | `description` `desc` `details` `detail` `remarks` `remark` `notes` `note` `comment` `comments` `text` |
| `due` | date | Due date, ISO 8601: 2027-01-15 or 2027-01-15T08:00:00Z. A CSV also takes 15.01.2027 (day first with dots) and 1/15/2027 (month first with slashes). | `due` `duedate` `deadline` `targetdate` `duedatum` |
| `level` | text | Storey name or number: Level 02, LVL2, L2, 2 all mean the same. Empty: taken from the element, else from z. | `level` `storey` `story` `floor` `lvl` `geschoss` `etage` |
| `tag` | text | The tag of the element (P-101A, a KKS code, a line number). Found in the model through the property you confirm in the dialog. | `tag` `equipment` `asset` `mark` `element` `component` `kks` `lineno` `equipmenttag` `assettag` `tagno` `tagnumber` `equipmentno` `equipmentid` `assetid` `mark` `kennzeichen` |
| `globalId` | IFC GlobalId | The 22 character IFC GlobalId of the element. The strongest anchor. | `guid` `globalid` `ifcguid` `ifcglobalid` `elementguid` |
| `x` | number | Easting of the pin in the unit and frame of the document (or of the dialog). | `x` `easting` `east` `xcoord` `xcoordinate` `positionx` `locationx` `coordx` `pointx` `pinx` |
| `y` | number | Northing of the pin. | `y` `northing` `north` `ycoord` `ycoordinate` `positiony` `locationy` `coordy` `pointy` `piny` |
| `z` | number | Height of the pin. Without z the level, then the elevation, then the middle of the model gives it. | `z` `elev` `zcoord` `zcoordinate` `positionz` `locationz` `coordz` `pointz` `pinz` `height` |
| `lat` | number | Latitude in degrees (WGS 84). Needs a georeferenced model and lon. | `lat` `latitude` `breite` |
| `lon` | number | Longitude in degrees (WGS 84). | `lon` `lng` `long` `longitude` `laenge` |
| `elevation` | number | Height for a row that has x and y or lat and lon but no z, in the unit of the document. | `elevation` `alt` `altitude` `ele` |
| `assignee` | text | A person. Dropped on import unless "Keep people's names" is ticked; never written to the log. | `assignee` `assignedto` `owner` `inspector` `raisedby` `author` `reporter` `responsible` `createdby` `zustaendig` |
| `labels` | list of text | Labels. In JSON a list, or one text with ; , or | between the labels. In CSV one cell with ; , or | between them. | `labels` `label` `tags` `keywords` |
| `props` | object | Properties in sets: { "Field": { "Specialty": "Mechanical", "Cost": 120.5 } }. In CSV one column per property named Set.Prop. Values are text unless the set's template says number, yes/no or date. | none; use `Set.Prop` |
<!-- fields:end -->

Anything else in an issue (a CSV column the table does not know, a JSON key it does not name) becomes a property of the set `Field`, so nothing is lost. A column you do not want: set its target to Ignore in the dialog.

## JSON

A document is an object that declares `"format": "xray-issue-import/1"`:

```json
{
  "$schema": "urn:xray:schema:issue-import:1",
  "format": "xray-issue-import/1",
  "source": { "name": "process-plant-punch", "system": "Site punch tool", "exported": "2026-12-01" },
  "frame": "ifc",
  "units": "m",
  "issues": [
    { "externalId": "PP-001", "title": "Pump P-101A coupling guard missing", "type": "Punch", "status": "Open", "priority": "High",
      "due": "2027-01-15", "level": "Grade +0.0", "tag": "P-101A", "labels": ["pump"],
      "props": { "Field": { "Specialty": "Mechanical" } } },
    { "externalId": "PP-052", "title": "Oil stain on the grade slab", "type": "Punch", "x": 12.4, "y": 3.1, "z": 0 }
  ]
}
```

Document keys: `format` (required), `issues` (required), `source` { `name` required, `system`, `exported` }, `frame` (`ifc` or `viewer`), `units` (`m`, `mm` or `ft`), `$schema` (informative). `source.name` names the list for the dedupe rule; `frame` and `units` are the starting values of the dialog (and of the operator parameters `frame` and `unit` when those are left at their defaults). They apply to the whole file; one file has one frame and one unit.

An issue needs a `title`; give an `externalId` too. Other keys are optional.

**A bare array** of issues, `[ { ... }, { ... } ]`, or an object with `issues` but no `format`, is still read, as before. It is not checked against the schema, and the older keys keep working (`id`, `position.x`, `psets.Field.Specialty`, header synonyms).

### Validation

A file that declares `format` is checked against the schema before anything is imported:

- A format other than `xray-issue-import/1`, a missing `issues`, or a problem in the header of the document (`source`, `frame`, `units`): the import stops with the first problems, each with its JSON pointer. Nothing changed.
- A problem in one issue (`/issues/3/lat must be at most 90`): that issue is left out and the others are imported. Each problem is listed in the import report and the console with its **JSON pointer** and its **row** (the first issue is row 2, so the numbers read like a CSV with a header).
- The console summary has one line, for example `schema xray-issue-import/1: 60 issues checked, 2 with problems (not imported), 3 problems`. The problem texts are fixed phrases; the log never holds a title, a description, a person or a value.

The checks are the schema's: `title` is text and not empty; `due` is ISO 8601; `globalId` has 22 characters of the IFC alphabet; `x`, `y`, `z`, `elevation`, `lat`, `lon` are numbers (`lat` -90 to 90, `lon` -180 to 180); `labels` a list of texts; `props` an object of objects of text, numbers or yes/no values. The viewer ships a small validator for exactly this subset; any validator for draft 2020-12 gives the same answers for the schema file.

## CSV

- First row is the header. Columns are named by the first column of the table above, or by one of its other header words.
- Separator `,` or `;`: the one that occurs more often in the header row. Quoted cells (RFC 4180) may hold the separator, quotes (`""`) and line breaks. A tab separated file is not read.
- Encoding UTF-8, with or without a byte order mark. Other encodings (Windows-1252) show as broken letters: save as UTF-8 first.
- **Properties**: a column named `Set.Prop` (`Field.Specialty`, `Safety.Hazard class`) is the property `Prop` of the set `Set`. `props.Set.Prop` and `psets.Set.Prop` mean the same. A column that is not in the table and has no dot becomes a property of `Field`. A header that equals a property of a template of the project goes to that property. Values stay text unless the template says number, yes/no or date.
- **Dates** (`due`, and date properties): `2027-01-15`, `2027-01-15T08:00:00Z`, `15.01.2027` (a dot means day first), `15/1/2027` (a slash means month first, unless the first number is over 12), two digit years mean 20xx. Anything else is an error for that row ("not a date").
- **Numbers**: a point or a comma as the decimal mark (`12.4`, `12,4`); no thousands separator.
- **Yes/no** (property of kind yes/no): `true`, `yes`, `ja`, `y`, `x`, `1` and `false`, `no`, `nein`, `n`, `0`.
- **Labels**: one cell, labels separated by `;`, `,` or `|`.
- **Units and frame**: x, y, z and elevation are in the unit chosen in the dialog (m, mm or ft; default m) and in the frame chosen there: IFC project coordinates (default; z may be left out) or the viewer frame (x, y up, z; all three needed). A point more than 500 m outside the model is an error for its row: check unit and frame. `lat` and `lon` are degrees and need a model with a map location. A CSV has no place for unit and frame; the dialog or the operator parameters set them.
- Column mapping: names in the table are taken as they are; other headers are guessed from the words and a sample of the values, and shown in the dialog with a "check" mark when unsure. The mapping is remembered per source name.

Template: `xray run issues.importSchema --param format=csv-template` (or **Download CSV template**) gives the header of all canonical columns and one example row.

## Limits

10 MB per file, 20,000 rows (issues), 200 columns. A description is cut at 2,000 characters, every other cell at 200. Over a limit the import stops before anything changes and says so. Rows are read in slices of 2,000 with a progress line.

## Dedupe

The key is the source name plus `externalId`, both trimmed and case-folded. The source name is `source.name` of a JSON document, else the text of the Source box, else the file name without date or version (`punch-2026-12-01.csv` is `punch`). An issue with the key in the project is updated in place (imported fields overwrite imported fields; guid, pin number, comments, viewpoints, a level set by hand, a pin moved by hand and, unless "Update status from file" is ticked, the status stay). The same key twice in one file: the first wins and the others are listed as errors. Issues of the source that the file no longer has are counted ("not in file") and never deleted. No `externalId`: every import adds the issue again, and the dialog warns.

## Where the pin goes

Per issue, the first that works:

1. `globalId`: the element with that GlobalId.
2. `tag`, through the element property you confirm in the dialog ("Find the tag property"; the operator parameter `tagProp`). One element: placed at its centre. Several: the nearest by x, y when it is clearly the nearest, else left ambiguous.
3. `x`, `y`, (`z`): the point. Without `z` the pin is at `elevation`, else 1 m above the storey of `level`, else mid-height of the model.
4. `lat`, `lon`: the point on the map of a georeferenced model.
5. Otherwise the issue is created without a pin ("unplaced") with the reason in the report.

The level is the text of `level` when present (matched to a storey), else the element's storey, else the storey at the pin's height.

## What is logged

One console group per import and one `issue.import` event in the ledger: file name, source name, format, counts (rows, created, updated, errors, duplicates, anchored by tag, ambiguous, placed by x,y,z, by lat/lon, unplaced), the names of the tag properties, timings, and for a JSON file that declares its format the validation counts. Row numbers, external ids, tags and JSON pointers appear in the error and unmatched tables. Never a title, description, person, label or property value.

## Samples

The Sample lists picker of the dialog offers the process plant punch list twice (`public/samples/process-plant-punch.csv` and the same 60 issues as `process-plant-punch.json` in this format) and the bridge inspection list (`bridge-inspection.csv`). `tools/make_sample_issue_lists.py` writes all three. The fixtures `tests/fixtures/field/punch-small.csv` and `.json` are older style files (header synonyms, `psets`, `position`); they are read as before.

## Not in version 1

Per issue `frame` and `units`; the people of a file are dropped unless "Keep people's names" is ticked; templates and private property flags are not carried by the file (use the templates editor). Version 2 (below) adds typed properties, links and two anchors. This viewer reads versions 1 and 2 and refuses a version it does not know instead of guessing.

## Keeping it true

`tests/issue-import-schema.test.ts` fails when the schema file, the parser's keys (`CANONICAL` and the synonyms in `importMap.ts`), the field table above or the operator output drift apart. After a change: `UPDATE_ISSUE_IMPORT=1 npx vitest run tests/issue-import-schema.test.ts` rewrites the schema file and the table.

# Version 2: xray-issue-import/2

A superset of version 1 for converters of line-of-business exports (RFI log, punch and quality, work orders, inspections): any number of typed properties and hyperlinks on any issue. Every field of version 1 keeps its meaning and a version 1 file is read exactly as before. The viewer does not know the systems: the converter writes this format. Schema: `public/schemas/xray-issue-import-2.schema.json` (`$id` `urn:xray:schema:issue-import:2`). Design: `docs/design/issue-import-v2.md`. Code: `importSchema2.ts` (the field table), `importValidate.ts` (`validateImportDocumentV2`), `importHeaders.ts`, `importLinks.ts`, `importProps.ts`, `importValidateOp.ts`.

## For a converter author

```
xray run issues.importSchema --param version=2 --param format=json-schema --out schema.json
xray run issues.importSchema --param version=2 --param format=csv-template --out template.csv
xray run issues.importSchema --param version=2 --param format=markdown --out format.md
xray run issues.validateImport --param file=rfi.json
```

`issues.validateImport` needs no model and imports nothing. It prints each problem with its JSON pointer (a CSV: row and column) and exits non-zero when the file would be refused or an issue would be left out. It never prints a value of the file. Example for a bad file:

```
xray: bad_params: rfi.json: xray-issue-import/2, 3 issues, 3 problems. 2 issues would be left out.
  row 2, /issues/0/links/1/url: the link has a secret in its query (a token, key or signature): link to the page, not to a signed download
  row 4, /issues/2/properties/1: repeats the set and name of /issues/2/properties/0; one issue has each property once
  row 4, /issues/2/links/0/url: the link must start with https:, http: or mailto:
```

## The document

```json
{
  "format": "xray-issue-import/2",
  "source": { "name": "rfi", "system": "RFI log", "exported": "2026-12-19T08:00:00Z", "recordUrl": "https://rfi.example.com/items/{externalId}", "complete": true },
  "issues": [
    { "externalId": "RFI-0042", "title": "Door D-12 fire rating", "type": "RFI", "status": "Open", "globalId": "1qc5HjZvrCsga38tqxQ3VC",
      "properties": [
        { "set": "RFI", "name": "Cost impact", "value": 1200, "unit": "EUR" },
        { "set": "RFI", "name": "Answered", "value": "2027-01-10", "type": "date" },
        { "set": "RFI", "name": "Internal note", "value": "Ask the client first", "private": true },
        { "name": "Spec section", "value": "08 71 00" }
      ],
      "links": [
        { "url": "https://docs.example.com/drawings/A-201.pdf", "label": "A-201", "kind": "document" },
        { "issue": { "source": "punch", "externalId": "P-0012" }, "label": "Raised punch item" }
      ] }
  ]
}
```

<!-- fields2:start -->
| Field | Type | Meaning | Other header words accepted |
| --- | --- | --- | --- |
| `externalId` | text or integer | Your own id of the issue. With the source name it is the dedupe key: a second import updates the issue instead of adding one. Without it every import adds the issue again. | `id` `no` `number` `ref` `item` `wo` `rfino` `rfinumber` `issueid` `issueno` `itemno` `itemid` `workorder` `workorderno` `punchno` `reference` `externalid` |
| `title` | text | The title (cut at 200 characters). Required in JSON; without one the issue is titled from its type and id. | `title` `subject` `summary` `name` `issue` `heading` |
| `type` | text | RFI, Punch, Inspection, Work order or any type of your project. Empty: the default type of the import (Punch). | `type` `category` `kind` `issuetype` |
| `status` | text | Open, In progress, Closed or a status of your project. Empty: Open. An issue that exists already keeps its status unless "Update status from file" is ticked. | `status` `state` |
| `priority` | text | For example Low, Medium, High. | `priority` `prio` `severity` `urgency` |
| `description` | text | Longer text (cut at 2,000 characters). | `description` `desc` `details` `detail` `remarks` `remark` `notes` `note` `comment` `comments` `text` |
| `due` | date | Due date, ISO 8601: 2027-01-15 or 2027-01-15T08:00:00Z. A CSV also takes 15.01.2027 (day first with dots) and 1/15/2027 (month first with slashes). | `due` `duedate` `deadline` `targetdate` `duedatum` |
| `level` | text | Storey name or number: Level 02, LVL2, L2, 2 all mean the same. Empty: taken from the element, else from z. | `level` `storey` `story` `floor` `lvl` `geschoss` `etage` |
| `tag` | text | The tag of the element (P-101A, a KKS code, a line number). Found in the model through the property you confirm in the dialog. | `tag` `equipment` `asset` `mark` `element` `component` `kks` `lineno` `equipmenttag` `assettag` `tagno` `tagnumber` `equipmentno` `equipmentid` `assetid` `mark` `kennzeichen` |
| `globalId` | IFC GlobalId | The 22 character IFC GlobalId of the element. The strongest anchor. | `guid` `globalid` `ifcguid` `ifcglobalid` `elementguid` |
| `x` | number | Easting of the pin in the unit and frame of the document (or of the dialog). | `x` `easting` `east` `xcoord` `xcoordinate` `positionx` `locationx` `coordx` `pointx` `pinx` |
| `y` | number | Northing of the pin. | `y` `northing` `north` `ycoord` `ycoordinate` `positiony` `locationy` `coordy` `pointy` `piny` |
| `z` | number | Height of the pin. Without z the level, then the elevation, then the middle of the model gives it. | `z` `elev` `zcoord` `zcoordinate` `positionz` `locationz` `coordz` `pointz` `pinz` `height` |
| `lat` | number | Latitude in degrees (WGS 84). Needs a georeferenced model and lon. | `lat` `latitude` `breite` |
| `lon` | number | Longitude in degrees (WGS 84). | `lon` `lng` `long` `longitude` `laenge` |
| `elevation` | number | Height for a row that has x and y or lat and lon but no z, in the unit of the document. | `elevation` `alt` `altitude` `ele` |
| `assignee` | text | A person. Dropped on import unless "Keep people's names" is ticked; never written to the log. | `assignee` `assignedto` `owner` `inspector` `raisedby` `author` `reporter` `responsible` `createdby` `zustaendig` |
| `labels` | list of text | Labels. In JSON a list, or one text with ; , or | between the labels. In CSV one cell with ; , or | between them. | `labels` `label` `tags` `keywords` |
| `props` | object | Properties in sets: { "Field": { "Specialty": "Mechanical", "Cost": 120.5 } }. In CSV one column per property named Set.Prop. Values are text unless the set's template says number, yes/no or date. | none |
| `upstreamId` | text or integer | The upstream id of the element (a Revit element id): matched to `source.key` of the source tree. Needs the tree loaded; without it the issue is unplaced and the reason says so. Anchor order: globalId, upstreamId, tag, space, x/y/z, lat/lon. | none |
| `space` | text | A room: the IfcSpace whose name, number or long name is this text. The pin goes at the centre of the room, 1 m above its floor. | none |
| `source` | text | The source of this issue: a `name` declared in `source` or `sources` (any letter case). It is the first half of the dedupe key, the default set of the properties and the owner of the record link. Default: `source.name`, or the only entry of `sources`. In CSV: a `source` column of a file with typed or link headers; an empty cell takes the source of the dialog or of the `source` parameter. | none |
| `estimate` | number or text | The work estimate of the issue: minutes (45) or an ISO 8601 duration ("PT45M"). Kept as the property Issue.Estimate; dispatch sheets with a walking order add it up. In CSV: a column issue.estimate. | none |
| `properties` | list of objects | Typed properties: { "name", "value", "set", "type", "unit", "private" }. Up to 500 per issue. In CSV one column per property: Set.Name [number EUR, private]. | none |
| `links` | list of objects | Hyperlinks: { "url" or "issue", "label", "kind" }. Only https, http and mailto. Up to 50 per issue. In CSV: link, link.<Label> [kind], issue.<Label> (source:externalId). | none |
<!-- fields2:end -->

### source

| Field | Meaning |
| --- | --- |
| `name` | Required in `source`. The source of every issue of the file that names none: the first half of the dedupe key, and the default set of `properties`, so the properties of different systems never mix (`rfi.Question`, `punch.Trade`). |
| `system`, `exported` | Informative; shown in the import dialog. |
| `recordUrl` | Link template. Each issue gets a `record` link made from it unless it has one. `{externalId}` and `{<field>}` of any core field except `assignee` are replaced, URL-encoded; an issue without a value for a placeholder gets no record link. The dialog has a box for it (also for a CSV). |
| `complete` | `true`: the file lists every issue of the source. Issues of this source imported before and missing now get the label `not-in-source` and the note "Not in the import of <date>"; their status stays unless "Close what the file no longer lists" is ticked. An issue that comes back loses the label. Default `false`; the dialog has a box. |

### Several sources in one list

One file can hold issues of several systems (RFI, punch, work order, inspection). Declare them in `sources`, and let each issue name its own:

```json
{
  "format": "xray-issue-import/2",
  "sources": [
    { "name": "rfi", "recordUrl": "https://rfi.example.com/items/{externalId}" },
    { "name": "punch", "complete": true }
  ],
  "issues": [
    { "source": "rfi", "externalId": "RFI-001", "title": "Door width", "type": "RFI" },
    { "source": "punch", "externalId": "FZ-P-001", "title": "Closer does not latch", "type": "Punch" }
  ]
}
```

- `sources` is a list of `{ name, system, exported, recordUrl, complete }`. `name` is required (1 to 80 characters) and unique, letter case does not count. At most 50. The file needs `source` or `sources`.
- An issue's `source` must be a declared name (`source.name` counts). Another name makes that issue invalid, at `/issues/<i>/source`, and it is not imported.
- An issue with no `source` takes `source.name`. With no `source` and one entry in `sources`, it takes that entry. With several entries and no `source`, the issue is invalid.
- Each source has its own dedupe key, default set of properties, record link (`{source}` is a field a template may use) and `complete`. `complete` flags only the issues of its own source; the others stay as they are.
- In a CSV with typed or link headers, a `source` column gives each row its source. An empty cell takes the source of the dialog or of the `source` parameter. In a CSV with plain headers `source` stays a property of the set `Field`.
- The dialog lists the sources and their row counts (read-only) and calls the name box "Default source". Its record link and Complete box apply to every source that has no own value. The console shows `sources: rfi 4, punch 5`.
- `issues.import` with `--param source=` names the default source for rows that name none. The sample is `public/samples/fzk-mixed.json`.

### properties

`name` (required, up to 80 characters; a dot or quote becomes a space), `value` (required: text up to 2,000 characters, a number or yes/no; `null` or `""` leaves the property out), `set` (default: `source.name`), `type` (`text`, `number`, `boolean`, `date` ISO 8601, `url`, `person`; default from the JSON type), `unit` (shown after a number, not converted), `private`.

- A `person` property is dropped on import unless "Keep people's names" is ticked, and never logged. A property named like a person word of version 1 (`inspector`, `raisedby`, `responsible`, `author`...) is a `person` unless the item gives another `type`. Kept person and `private` properties get a private definition in the templates, so they follow the one existing rule: kept in the viewer, never in the console, the ledger, labels, BCF, field pages, PDFs or reports unless the user opts in.
- A template for the set wins over `type`; its private flags apply, and a private item is never made public.
- A date is stored as `YYYY-MM-DD`, a url is checked like a link.
- Each property is a column of the issue table and filter as `Set.Name`, number and date typed.
- Version 1 `props` are still read; on the same set and name `properties` wins.
- Limits: 500 properties per issue. The same set and name twice in one issue is an error of that issue, with both JSON pointers.

### links

`url` or `issue` (exactly one), `label` (up to 200 characters; default the host and the last part of the path, or the target's `#n title`), `kind` (`record`, `document`, `photo`, `related`, or any word up to 40 characters; default `related` for an issue link, else `other`). At most 50 per issue.

- Only `https:`, `http:` and `mailto:`. Refused: other schemes, a user name or password in the URL, and query parameters (or fragment parameters) named `token`, `access_token`, `key`, `apikey`, `sig`, `signature`, `password`, `auth`, `code` in any case. The error says: link to the page, not to a signed download. Secrets are refused, never stripped.
- `issue` is another issue by its dedupe key (`source`, `externalId`), from this file or another one, imported earlier or later; until then it shows "not imported yet". Clicking it selects and frames the target.
- Shown in the Properties panel, the pin hover card (the record link), and the issue cards of field pages and PDFs unless the export dialog's "Links" box is cleared (ticked by default). On a page the record link is on the front of the card as "Open in" and `source.system` (else the source name). They open in a new tab with `rel="noopener noreferrer"` and no referrer. Field pages keep `default-src 'none'` and make no request for a link.
- BCF: a `url` link is written as a `ReferenceLink`, a `document` link also as an external `DocumentReference`; labels and kinds are in the viewer's side file. A BCF `ReferenceLink` is read as a link of kind `other` (the same checks apply).

### Anchors added in version 2

`upstreamId` (matched to `source.key` of the source tree; needs the tree loaded, else the issue is unplaced and the reason says so) and `space` (an `IfcSpace` by name or long name, the pin at the centre of the room 1 m above its floor). Order: `globalId`, `upstreamId`, `tag`, `space`, `x`/`y`/`z`, `lat`/`lon`.

### CSV

The same file as rows; the version 1 columns are unchanged and up to 1,000 columns are read when a header uses the forms below (else 200 columns).

| Header | Meaning |
| --- | --- |
| `Set.Name` | A property (text), as in version 1. |
| `Set.Name [number]`, `[date]`, `[yes/no]`, `[url]`, `[person]`, `[private]` | A typed property. Words combine: `[number, private]`; a unit: `[number EUR]`. Without a set the property goes to the set of the source. |
| `link`, `link.<Label>` | A link; `link.A-201 [document]` gives the kind. |
| `issue.<Label>` | A link to another issue; the cell is `source:externalId`. |
| `upstreamId`, `space` | The two anchors (`space` in a file with such headers). |

## Re-import

The properties and links of an issue that came from its source are replaced as a whole by the next import (each property and link carries its origin, `import` or `user`); those the user added in the viewer stay.

## Several lists in one run

On the command line `--issues` can be given once per list, so the exports of separate systems go into one run: `xray batch jobs.json --issues rfi.json --issues punch.json --issues workorders.csv --out maps/ model.ifc`. Each list is imported in turn and keeps the source of its own file (`source.name`, else the file name), so a job can pick one system with `where` or split by `Type`. Only CSV and JSON lists combine; a bcfzip stays alone, and `--issues-param source=` is refused with more than one list. With `--json` the import reports are dropped so the output stays JSON; without it each list prints a `[issues] <file>: ...` line on standard error.

## Samples (version 2)

`public/samples/fzk-mixed.json` holds twelve RFI, punch and inspection issues of three sources in one file.

`public/samples/fzk-rfi.json`, `fzk-punch.json` and `fzk-workorders.csv` (`tools/make_sample_issue_lists.py`): typed and private properties, record links, document links, links between the files (an RFI that raised a punch item, a punch item closed by a work order), and one `complete` file with an issue missing on purpose. They are in the Sample lists picker.

## Keeping it true (version 2)

`tests/issue-import-schema-v2.test.ts` keeps the schema file and the table above in step with the code: `UPDATE_ISSUE_IMPORT=1 npx vitest run tests/issue-import-schema-v2.test.ts`.
