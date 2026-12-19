# Issue import v2: any properties and links on any issue

Status: proposed, 2026-12-19, being built. Asked for by the owner: one import format that exports from separate line-of-business systems (RFI, punch and quality, work orders, inspections) can be converted into, with an arbitrary list of properties and hyperlinks on any issue. The owner writes the converters; the viewer does not need to know the systems.

Built 2026-12-19, all six steps. As built, different from the text below: names are cut at 80 characters, not 100 (the existing property name check caps there); the hover card shows only the record host as text ("Record: host") because the card does not take clicks, the clickable links are in Properties; links to other issues are not written to field pages or PDFs (only url links are); `upstreamId` is reported as an anchor `tag` on property `source.key`, `space` as `xyz` on property `space`, and a room without geometry in the model is unplaced with that reason (the FZK-Haus rooms have none); `date` values are stored as `YYYY-MM-DD`; private and person properties get private template entries on import; `issues.import` has no new parameters (it reads `recordUrl` and `complete` from the file); a CSV `space` header is recognised only in a file with version 2 headers; editing an imported property by hand does not change its origin, the next import replaces it. The one v1 test changed is the one that expected `xray-issue-import/2` to be refused (now `/3`).

Added later, several sources in one list: the file may carry `sources` (a list of `{ name, system, exported, recordUrl, complete }`, names unique case-insensitively, at most 50) beside or instead of `source`, and each issue may name its `source`. As built: the name must be declared in `source` or `sources`, otherwise that issue is invalid at `/issues/<i>/source` (the problem text names the undeclared source, up to 80 characters, and the declared ones); an issue with no `source` takes `source.name`, else the only entry of `sources`, else it is invalid. Each source has its own dedupe key, default property set, record link and `complete` flagging. A CSV `source` column is read only in a file with version 2 headers (as `space`); an empty cell is the default source (dialog, `issues.import` param `source`, file name). `source` is a record URL field, so `{source}` works in a template. The schema asks for `source` or `sources` (`anyOf`), so a file with neither is refused at the document (it was a required `source`). The report and ledger name the sources with row counts only when there are several. See `web/docs-features/issue-import.md`.


## What v1 has, and what it lacks

`xray-issue-import/1` (`web/docs-features/issue-import.md`, `src/issues/import*.ts`) reads CSV and JSON. It has:
- the core fields (id, title, type, status, priority, due, level, labels, assignee),
- dedupe by source plus `externalId`,
- anchors (GlobalId, tag, x/y/z, lat/lon),
- `props` as named sets (`{ "Field": { "Specialty": "Mechanical" } }`, CSV `Set.Prop`).

| Need | v1 |
|---|---|
| Any number of properties, any names | Yes in JSON (`props` sets); CSV up to 200 columns in all |
| Typed values (number, date, yes/no, link) | Only through a template made in the viewer; otherwise text in CSV |
| A property that is a person | Only `assignee`; a person in a property is kept as text |
| A private property (kept in the viewer, never exported) | Only through a template |
| Hyperlinks (the record in the source system, documents, photos) | No. BCF `ReferenceLink`s are read and written but never shown |
| A link from one issue to another, across systems | No |
| Issues a system no longer lists | Not noticed |

## The format: `xray-issue-import/2`

A superset of v1: every v1 field keeps its meaning, and a v1 file is still read. A v2 file is refused by a viewer that reads only v1, with the versions it reads.

```json
{
  "format": "xray-issue-import/2",
  "source": {
    "name": "rfi",
    "system": "RFI log",
    "exported": "2026-12-19T08:00:00Z",
    "recordUrl": "https://rfi.example.com/items/{externalId}",
    "complete": true
  },
  "issues": [
    {
      "externalId": "RFI-0042",
      "title": "Door D-12 fire rating",
      "type": "RFI",
      "status": "Open",
      "globalId": "1qc5HjZvrCsga38tqxQ3VC",
      "properties": [
        { "set": "RFI", "name": "Question", "value": "Is EI 30 enough for D-12?" },
        { "set": "RFI", "name": "Cost impact", "value": 1200, "unit": "EUR" },
        { "set": "RFI", "name": "Answered", "value": "2027-01-10", "type": "date" },
        { "set": "RFI", "name": "Ball in court", "value": "Architect" },
        { "set": "RFI", "name": "Raised by", "value": "A. Person", "type": "person" },
        { "name": "Spec section", "value": "08 71 00" }
      ],
      "links": [
        { "url": "https://docs.example.com/drawings/A-201.pdf", "label": "A-201", "kind": "document" },
        { "issue": { "source": "punch", "externalId": "P-0012" }, "label": "Raised punch item", "kind": "related" }
      ]
    }
  ]
}
```

### `source`

| Field | Meaning |
|---|---|
| `name` | The source of the issues of the file that name none: the first half of the dedupe key, and the default set of `properties`. Required in `source`; a file needs `source` or `sources`. |
| `system`, `exported` | Informative, shown in the import report. |
| `recordUrl` | A link template. Each issue gets a `record` link made from it, unless it has one. `{externalId}` and `{<field>}` of any core field are replaced, URL-encoded. |
| `complete` | `true`: the file lists every issue of the source. Issues of this source that were imported before and are missing from the file are flagged (Re-import). Default `false`. |

### `properties`

A list. Each item is one property of the issue.

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | The property name, any text up to 100 characters. |
| `set` | no | The set it belongs to. Default: the `source.name` of the file, so the properties of different systems never mix (`rfi.Question`, `punch.Trade`). |
| `value` | yes | Text (up to 2,000 characters), number or yes/no. `null` or `""`: the property is left out. |
| `type` | no | `text`, `number`, `boolean`, `date` (ISO 8601), `url` (shown as a link), `person`. Default: from the JSON type of the value (text, number, yes/no). |
| `unit` | no | Shown after a number (`1,200 EUR`). Not converted. |
| `private` | no | `true`: kept in the viewer, never in the console, the ledger, labels or an exported file (BCF, field pages, reports) unless the user opts in, like a private template property. |

- **People:** a `person` property is dropped on import unless "Keep people's names" is ticked, and never logged, as `assignee` is. A property whose name is one of the person words of v1 (`inspector`, `raisedby`, `responsible`, `author`...) is a `person` unless the item gives another `type`.
- **Columns:** each property is a column of the issue table, the issue filter, issue search sets and the top-bar search, as `Set.Name` (`"rfi.Cost impact" > 1000`). A `date` column sorts and filters as a date, a `number` as a number.
- **Templates:** when the viewer has a template for the set, its kinds win over `type` and its private flags apply.
- **v1 `props`:** still read. Both may be given; on the same set and name, `properties` wins.
- **Limits:** 500 properties per issue. The same set and name twice in one issue is an error of that issue, with both pointers.

### `links`

A list. Each item is one link.

| Field | Meaning |
|---|---|
| `url` | `https:`, `http:` or `mailto:`, up to 2,000 characters. |
| `issue` | Instead of `url`: `{ "source": "...", "externalId": "..." }`, another issue by its dedupe key. The target may come from another file or a later import; until then the link shows "not imported yet". |
| `label` | Up to 200 characters. Default: the host and the last part of the path, or the target's `#n title`. |
| `kind` | `record` (the issue in its own system), `document`, `photo`, `related`, or any other word. Default `related` for an issue link, else `other`. |

- **Refused:** other schemes (`javascript:`, `data:`, `file:` and the rest), a user name or password in the URL, and query parameters named like a secret (`token`, `access_token`, `key`, `apikey`, `sig`, `signature`, `password`, `auth`, `code`). The import error says: link to the page, not to a signed download. A secret must never reach a field page or a BCF file.
- **Limits:** 50 links per issue.
- **Where they show:**
  - the issue in the Properties panel and the issue detail,
  - the pin's hover card (the record link only),
  - the issue cards of field pages and PDFs (the pinmap), unless the export dialog's "Links" box is cleared (it is ticked by default).
- **How they open:** in a new tab, with `rel="noopener noreferrer"` and no referrer, so the field page's address never reaches the other system. Labels are set with `textContent`, and a link is made only after the URL is parsed and its scheme checked. Field pages keep CSP `default-src 'none'`: opening a link is a navigation the user makes, not a request of the page.
- **An issue link** selects and frames the target issue when clicked.
- **BCF:**
  - Export: a `url` link is a `ReferenceLink`, a `document` link also a `DocumentReference` (external, the label as description). The labels and kinds go in the viewer's side file.
  - Import: `ReferenceLink`s become links of kind `other`.

### Anchors added in v2

| Field | Meaning |
|---|---|
| `upstreamId` | The upstream id of the element (a Revit element id): matched to `source.key` of the source tree (`source-tree.md`). Needs the tree loaded; without it the issue is unplaced, and the reason says so. |
| `space` | A room: the `IfcSpace` whose name, number or long name is this text. The pin goes at the room's centre, 1 m above its floor. |

The anchor order becomes: `globalId`, `upstreamId`, `tag`, `space`, `x`/`y`/`z`, `lat`/`lon`.

### CSV

The same file as rows. The v1 columns are unchanged.

| Header | Meaning |
|---|---|
| `Set.Name` | A property (text). |
| `Set.Name [number]`, `[date]`, `[yes/no]`, `[url]`, `[person]`, `[private]` | A typed property. Several words may be combined: `[number, private]`. A unit: `[number EUR]`. |
| `link` | A link, no label. |
| `link.<Label>` | A link with that label. `link.A-201 [document]` gives the kind. |
| `issue.<Label>` | A link to another issue: the cell is `source:externalId`. |
| `source.recordUrl` | Not a column: the dialog has a box for it. |

Header words are matched as in v1 (case and punctuation ignored) for the v1 fields only. Property and link headers keep their spelling. The CSV column limit goes from 200 to 1,000.

## Re-import

- The `properties` and `links` of an issue that come from its source are replaced as a whole by the new import. Those the user added in the viewer stay: each property and link carries its origin (`import` or `user`).
- With `source.complete`, each issue of this source that is missing from the file gets the label `not-in-source` and a note "Not in the import of <date>". Its status stays, unless "Close what the file no longer lists" is ticked in the dialog. An issue that comes back loses the label.
- The import report and the ledger event count the flagged issues.

## Validation for converters

- `public/schemas/xray-issue-import-2.schema.json` (JSON Schema draft 2020-12), generated from the field table like v1's, with the drift test.
- `xray run issues.importSchema --param version=2 --param format=json-schema|csv-template|markdown` writes the schema, a CSV template and the reference.
- `xray run issues.validateImport --param file=rfi.json` checks a file without a model and without importing. It prints each problem with its JSON pointer or CSV row and column, and exits non-zero when the file would be refused. This is the converter's test.

## Sample

`tools/make_sample_issue_lists.py` also writes three v2 files for the FZK house:
- `fzk-rfi.json`, `fzk-punch.json` and `fzk-workorders.csv`, from three made-up systems,
- typed properties, private properties, record links from `recordUrl`, document links,
- links between the files (an RFI that raised a punch item, a punch item closed by a work order),
- one `complete` file with an issue missing on purpose.

They join the Sample lists picker.

## Build plan

| Step | What |
|---|---|
| 1 | Schema v2 (field table, schema file, template, docs table, drift test); parser and validator for `properties`, `links`, `source.recordUrl`, `source.complete`, the CSV headers; `issues.validateImport` |
| 2 | The issue model: properties with type, unit, private, origin; links; storage, BCF side file and BCF `ReferenceLink`/`DocumentReference` mapping; re-import replacement and `complete` flagging |
| 3 | Display: the Properties panel and issue detail (properties by set, links), the hover card's record link, issue links that select their target; the issue table columns typed |
| 4 | Field pages and PDFs (the pinmap): properties and links on the issue cards, the "Links" box of the export dialog, private properties left out |
| 5 | Anchors `upstreamId` and `space` |
| 6 | Samples, docs (issue-import.md for v2, the manual section), CHANGELOG |

Tests: the schema drift test; parse and validate of each new field and each refusal (schemes, secrets, duplicates, limits); CSV headers with types and units; re-import replacement and `complete`; BCF round trip of links; a field page that shows a link and leaves out a private property; the anchors. A smoke: import the three sample files, open an RFI, follow its issue link to the punch item, export a field page and find the record link in it.

## Decisions (proposed defaults)

1. The default set of a property is the source name, so systems never mix.
2. Links go into field pages by default (the export dialog can leave them out). Secrets in URLs are refused at import, not stripped.
3. Missing issues of a `complete` source are flagged, not closed, unless asked.
4. No per-system profiles in the viewer: the converter writes this format.
