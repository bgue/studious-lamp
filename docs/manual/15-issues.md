# 15. Issues

## 15.0 The problem

A clash is found on Monday. On Wednesday three people believe someone else has dealt with it. On Friday it is still there. A
picture of the clash, even a good one with a red cloud on it, does not fix this. Nobody owns a picture. What is missing is a
name next to the problem, a state ("open", "resolved"), a date and a place to talk.

## 15.1 When something needs an owner: make an issue from a view

**The idea.** An **issue** is a problem someone must act on. It has a status, a priority, an assignee, a due date, comments and
a history. It does not hold the picture itself. It *points at* one or more views (chapter 13). A view says "look here". An
issue says "and someone must do something about it".

This split has a use. A view can exist alone, with no owner, as a bookmark or a note. An issue is always made *from* a view, so
it always has a place to look at. Several issues can sit on several views. One view belongs to at most one issue.

Two quick ways to start:

- On a view: **Make issue** (in the row menu **⋯** or in the view detail).
- In the **Issues** tab: **New issue**. It captures the current view first, saves it in the Views list, and then opens the
  dialog.

**Try it.** Use the **FZK-Haus** sample. Do 14.1 first, so that a view with drawings exists.

1. Open the **Views** tab. Click the row of your view with drawings. Its detail opens.
2. In the detail, a list beside the button **Make issue** offers **New issue** and **Add to: <issue>** for each issue that already
   exists. Leave **New issue** chosen and click **Make issue**.
3. The viewer restores the view, makes the issue from the view's title and note with status **Open**, and takes a snapshot.
   The view's row now has the tag `Issue`, and its detail says `In issue: <title>` with **Open issue**.
4. Open the **Issues** tab. Your issue is in the list with status, priority, the number of views, comments and assignee. The
   status bar shows `1 open issues`.
5. Click the issue. Its detail opens in the **Properties** tab on the right (on a phone, in the same sheet, with `‹ Issues` to go back),
   and the first view comes back (camera, selection, hides, colours, cut planes). **Clear** undoes what applying the view changed.
   The list stays open for moving to the next issue.
6. Back in the Views tab, click **In an issue** to list the views that issues point at.

Now try the other direction: select a different element, then in the Issues tab click **New issue**. The dialog is headed
**New issue**. Fill **Title** and **Description**. Pick **Type**,
**Status** and **Priority**. Add **Labels** and **Assigned to**. **Author** is remembered. Two options sit below:
**Attach a snapshot of the current view**, on by default, and **Click the model to place the pin (else: middle of the
selection)**. Click **Create issue**. You get a second issue with its own view.

> Picture (issues-tab): the Issues tab with two issues, and on the right the Properties tab with the first one open: its snapshot, the drawing burned in, and the views block under it.

## 15.2 Status, priority, assignee, due date, comments, history

An issue's detail has, from top to bottom:

- A snapshot with the drawings burned in.
- **Type**, **Status** and **Priority** lists. Type is the class of the issue: **RFI**, **Punch**, **Inspection**, **Work
  order**, the types a BCF file brings, and any you add with **Add type...** at the end of the list. The list row shows the type
  as a badge with the colour its pin has now. Statuses are **Open**, **In Progress**, **Resolved** and **Closed**. Priorities are
  **Low**, **Normal**, **High** and **Critical**. A BCF file you opened may add its own words, and they show too.
- **Assignee** and **Due date**.
- **Description**: a box for several lines. It is saved when you leave it, like the other fields.
- **Properties**: the key and value sets of the issue (15.2a).
- **The views of the issue**: one row per view with a thumbnail and the buttons **Apply**, **Clear**, **Edit drawings** and
  **Open in Views**. Where a view is tied to the model, the **3D · Plan · Section** switch sits under it (13.3).
- **Add current view**: saves what you see now as a view and adds it to this issue. Use it when the problem looks different
  from another side.
- **Place pin** and **Remove pin**. A pin is a numbered marker on the model. Click **Place pin**, then click the model. The
  number belongs to the issue, and it never changes when other issues are removed or the list is filtered. Behind geometry the
  pin fades and gets a dashed rim. Off screen it becomes a marker at the edge of the view.
- The **comments** with **Add comment**. The author is the name in the **Author** box, which the viewer remembers.
- **History**: created, each comment, last change.
- **Export BCF 2.1**, **Export BCF 3.0** and **Delete issue** (chapter 17).

**List and search.** The list has a search box and the chips **All**, **Open** and **Closed**, each with a count. Search
matches title, description, assignee, labels and comment text. The top-bar search also finds issues (every word must match; a
title hit ranks above a description hit, which ranks above a comment hit) and finds views by name in a section of their own.
`Enter` opens the issue and brings its view back.

**Status bar.** `N open issues` counts the issues of the loaded model that are not resolved, closed, done, solved, completed,
rejected, cancelled, fixed or verified. Click it to open the Issues tab on the **Open** chip.

**On a phone.** The Issues tab is a bottom sheet. It steps aside while you draw and returns on **Done**. The cross closes it.

**Only this model's issues.** Every issue belongs to the model it was made on. The Issues tab, its counts, the report, Nearby, the
BCF export and the exported pages hold only the issues of the model that is open. Issues of another model are not listed or
drawn; they stay in the browser's storage (and in the session) and come back when that model is open again. If the model is a
newer revision of the same file name, the issue is listed with the tag `revised model`, and drawings that can no longer sit on
their elements are flagged as detached (14.2).

## 15.2a Properties: key and value sets

An issue can carry any number of property sets, such as `Field` (Specialty, Area, Crew, Due) or a set you name yourself
(`Safety`: Risk, Check date). The **Properties** block of the detail shows every set of the issue, not only the template's:
a heading with the set name, and one row for each property with the key, the value, a **private** box and a **×** button.

- **Edit** a value in its row; it is saved when you leave the box. The value has a type, shown by the box: text, number,
  true/false or date (`2026-12-24`). A number box refuses text. Clear a value to remove the property.
- **+ Property** adds a row to that set: key, type, value. A key the set already has is refused; edit it instead.
- **+ Property set** adds a set, blank or from a template (the template's defaults are filled in). **Rename** moves the values
  of one set to another name on this issue; **Delete set** removes the set from this issue (click twice).
- **Private** keeps a property out of the console, the ledger, a label and every export (chapter G). A private row says so.
  It follows the property when the set is renamed.
- **Many issues at once.** Click a list row with `Ctrl` (or `Shift`) to pick it instead of opening it, or use **Select shown
  issues** under **Query, grouping, sets**. The panel then shows **Set property on N issues**: set, key, type, value, **Set on N**
  and **Remove from N**.

The properties are queried as `Set.Prop` (`Field.Specialty`) or by the bare key when only one set has it.

### Choose the word for an issue type

A site may not want to say "Work order". The setting `issues.typeWords` is a map from the stored type to the word people see:

```json
{ "issues": { "typeWords": { "Work order": "Task" } } }
```

An empty word (`"Work order": ""`) shows the type as plain **Issue**, and it leaves the pick lists. The word is used in the lists, filters, menus, maps, field pages, PDF sheets and CSV files. The stored type does not change: imports, BCF files and saved filters keep working, and a filter accepts either word.

- **For yourself**: set `issues.typeWords` in Settings, or load a configuration file with the lines above. This browser remembers it.
- **For a site**: put the lines in `xray.config.json` next to the viewer, or in `web/public/xray.config.json` before a build. It applies until someone sets their own.
- **On the command line**: `xray run`, `run-task` and `batch` take `--config FILE`.

It does not change text that people wrote, such as titles and descriptions, or names in the file formats.

## 15.2b Pins: colour, hide, show only

The **Pins** row of the Issues tab is always in view. **Colour by** picks what the pin colours mean: Type, Status, Level, a
property such as Specialty, or a location (unit, part, cell). The legend under it lists the groups with their counts. **Click**
a group to hide its pins and rows; **Shift-click** to show only that group. **Reset pins** brings back all pins coloured by type.

The same can be done in the scripting language, on any condition of the issue query (the language of the filter box):

```
run issues.pinsColour(by = "Type")
run issues.pinsHide(where = "Type = 'RFI'")
run issues.pinsOnly(where = "Field.Specialty = 'Electrical' AND unit = '20'")
run issues.pinsShow(where = "Type = 'RFI'")
run issues.pinsReset
run issues.filter(where = "status = 'Open'")
```

`pinsColour` takes `Type`, `Status`, `Level`, `Set.Prop` or a location role. `pinsHide` takes the pins of the matching issues
out, `pinsShow` puts them back, `pinsOnly` shows only them; they apply in the order you run them, and follow an issue that
changes. They change the pins only; the list stays. `issues.filter` filters the list and the pins; an empty `where` clears it.
The Pins row names the rules that are in force. The same operators are in the command palette (`Ctrl+Shift+K`) and for agents.

## 15.2c Related issues: same level, same unit, within N metres

To see "all inspections on the same level as ABC-123", open ABC-123 and use **Find related...** in its detail. Choose the types
(Any type, or one or more), the relation (on the same level; in the same unit, part or cell; within N metres; within N metres
in plan) and the reference (it starts as this issue: its id, else `#` and its pin number). **Show related** puts the query in the
filter and goes to the list: `type = 'Inspection' AND sameLevel('ABC-123')`. The list, the pins and **Save as set** all use it.

When the relation is a distance, each row shows its **Distance**, the nearest first, the reference issue is marked in amber, and a
translucent sphere (or, in plan, a disc) of that radius is drawn around the reference pin. **Clear filter** takes all of it away.
An issue without a pin has no distance and is never "within". You can write the same in the query box:

```
Type = 'Inspection' AND sameLevel('ABC-123')
Type = 'Inspection' AND distance('ABC-123') <= 10
same('#12', 'unit') AND Type IN ('RFI', 'Punch')
```

`ABC-123` can be an external id, a pin number (`#12`), a title, or the tag, name or GlobalId of an element. Two matches is an
error that lists both. The top-bar search takes the phrases `inspections same level as ABC-123` and `RFI within 5 m of #12`.
In a script or on the command line: `xray run issues.related --param ref=ABC-123 --param relation=level --param types=Inspection
model.ifc --bcf issues.bcf` prints the matching issues with their distances.

## 15.3 Issues from checks: penetrations and clearance, deduplicated

**The problem.** The penetration check lists 140 places where pipes cross walls with no opening. You do not want to type 140
issues. And on Thursday you run the check again after a fix, and you do not want 140 new ones.

**The idea.** Both the **Penetrations** drawer (chapter 11) and the **Clearance** results (chapter 10) have an **Issues**
block with **Raise issues from results**. Each result becomes one issue. The viewer remembers which result an issue came from,
by the type of the check plus the sorted pair of GlobalIds. A second run raises only the results that have no issue yet.

**What an issue from a check contains.**

- A title such as `Penetration: Duct-12 through Wall-3` or `Clearance 120 mm < 300 mm: Pipe-4 / Beam-9`.
- Type `Clash`, and the labels `clash` and `penetration` or `clearance`.
- A priority from the severity. For penetrations: no opening, or one that is too small, is High. Unknown is Normal. A fitting
  opening is Low. For clearance: touching is High.
- The two elements as the selection. The camera frames the pair, with a pin and a snapshot.
- A view with a drawing tied to the pair: a rectangle around the region. Because it is tied, the issue gets the
  **3D · Plan · Section** switch and a Plan and Section in the report.

**Which rows.** Penetrations: the selected rows, else the filtered rows of the table. Clearance: every clashing or tight pair of
the last run (the clearance colouring must be on, with a focus).

The block shows three counts: new, already raised, and not found in the latest run.

**Results that disappear.** After a fix, a pair may no longer be reported. The viewer never deletes its issue. It adds one
comment, `Not found in latest run`. **Close n not found** then sets the status of those still open to **Closed**. If the pair
comes back, the issue gets `Found again in the latest run`. A pair is only judged "not found" when the run could have found it:
a different focus or scope says nothing about it.

**Batch limit.** Above 200 new results the block asks first: **Raise top 200 by severity**, **Raise all n** or **Cancel**. While
it works it shows `Raising issues d / n` and a **Stop** button.

## 15.3a Importing a list: the published format

**The problem.** The punch list lives in a spreadsheet, or in the export of the site tool, and you want it in the viewer as issues, pinned to the right pump or valve. Every tool names its columns differently. Without a written format, you find out what the importer accepts by trying.

**The idea.** The importer reads CSV and JSON. Its format has a name and a version, `xray-issue-import/1`, and a JSON Schema that says exactly what a file may hold. A CSV uses the same names as column headers. The importer still guesses other header words (`Subject`, `Equipment`, `Due date`), but the names below always work and need no guessing.

**Try it.**

1. Open the Process plant sample, then **Import list** in the Issues tab, and pick **Process plant: punch, RFI, inspection and work-order list** under **Sample lists**. The same 60 issues are also there as JSON.
2. Press **Format and schema...** to read the field reference in the dialog. **Download schema** saves the JSON Schema; **Download CSV template** saves a CSV with all columns and one example row.
3. Press **Find the tag property**, then **Import**. Pins appear on the equipment whose tag the list names.

From the command line: `xray run issues.importSchema --param format=json-schema --out schema.json` (also `csv-template` and `markdown`).

**A JSON file** is an object that declares its format:

```json
{
  "format": "xray-issue-import/1",
  "source": { "name": "process-plant-punch", "system": "Site punch tool" },
  "frame": "ifc",
  "units": "m",
  "issues": [
    { "externalId": "PP-001", "title": "Pump P-101A coupling guard missing", "type": "Punch",
      "status": "Open", "priority": "High", "due": "2027-01-15", "level": "Grade +0.0", "tag": "P-101A",
      "props": { "Field": { "Discipline": "Mechanical" } } },
    { "externalId": "PP-052", "title": "Oil stain on the grade slab", "type": "Punch", "x": 12.4, "y": 3.1, "z": 0 }
  ]
}
```

**A CSV file** with the same two issues (a column `Field.Discipline` is the property `Discipline` of the set `Field`):

```
externalId,title,type,status,priority,due,level,tag,x,y,z,Field.Discipline
PP-001,Pump P-101A coupling guard missing,Punch,Open,High,2027-01-15,Grade +0.0,P-101A,,,,Mechanical
PP-052,Oil stain on the grade slab,Punch,Open,,,,,12.4,3.1,0,
```

A bare list of issues, `[ {...}, {...} ]`, and a JSON object without `format` are still read, as before.

**The fields.** `title` is the only one a JSON issue must have. Give an `externalId` as well: it is what lets a second import update the issues instead of adding them again.

| Field | Type | Meaning |
| --- | --- | --- |
| `externalId` | text or integer | Your own id. With the source name it is the dedupe key. |
| `title` | text | The title. |
| `type` | text | RFI, Punch, Inspection, Work order or your own type. Empty: Punch. |
| `status` | text | Open, In progress, Closed or your own. Empty: Open. |
| `priority` | text | For example Low, Medium, High. |
| `description` | text | Longer text. |
| `due` | date | `2027-01-15`. A CSV also takes `15.01.2027` and `1/15/2027`. |
| `level` | text | Storey name or number: `Level 02`, `L2` and `2` are the same. |
| `tag` | text | Tag of the element: `P-101A`. |
| `globalId` | IFC GlobalId | 22 characters. The strongest anchor. |
| `x`, `y`, `z` | number | Pin position in the unit and frame of the file or the dialog. |
| `lat`, `lon` | number | Degrees. Needs a model with a map location. |
| `elevation` | number | Height for a row with x, y but no z. |
| `assignee` | text | A person. Dropped unless **Keep people's names** is ticked. |
| `labels` | list of text | In CSV, one cell with `;`, `,` or `|` between labels. |
| `props` | object | `{ "Set": { "Prop": value } }`. In CSV one column `Set.Prop` for each property. |

The full table, with the other header words each field accepts, is in `docs-features/issue-import.md`.

**How it works.** A JSON file that declares `format` is checked against the schema before anything is imported. A wrong format version, or a mistake in the header of the document, stops the import with the first problems. A mistake in one issue (a latitude of 120, a missing title) leaves that issue out and imports the rest. Every problem is listed with its JSON pointer and row, for example `/issues/3/lat must be at most 90` on row 5, and the console summary says how many issues were checked and how many had problems. The log never holds a title, a person or a value. A file without `format` is not checked.

Each issue is placed by the first of these that works: its `globalId`; its `tag`, through the element property you confirm in the dialog; `x`, `y` and `z`; `lat` and `lon`; otherwise it is created without a pin and the report says why. Dedupe is by source name plus `externalId`, trimmed and case-folded; the first row of a file wins.

**Limits and gotchas.**

- 10 MB, 20,000 rows and 200 columns per file. Over a limit nothing is imported.
- CSV: UTF-8 (a byte order mark is fine), separator `,` or `;`. A tab separated file or Windows-1252 text is not read right: save as UTF-8 CSV.
- Frame (IFC project or viewer coordinates) and unit (m, mm, ft) are one setting for the whole file: in JSON the keys `frame` and `units`, in CSV the dialog.
- A column or key the format does not name becomes a property of the set `Field`.
- Version 1 has no per-issue unit or frame, and no templates or private flags in the file. Version 2 (below) adds typed properties with a private flag.

**Version 2: properties and links from any system.** The format `xray-issue-import/2` is version 1 plus any number of typed properties and hyperlinks on each issue, for exports of an RFI log, a punch or quality system, work orders or inspections. The viewer does not know those systems: your converter writes the file. A version 1 file is read exactly as before.

```json
{
  "format": "xray-issue-import/2",
  "source": { "name": "rfi", "recordUrl": "https://rfi.example.com/items/{externalId}", "complete": true },
  "issues": [
    { "externalId": "RFI-0042", "title": "Door D-12 fire rating", "type": "RFI", "globalId": "1qc5HjZvrCsga38tqxQ3VC",
      "properties": [
        { "set": "RFI", "name": "Cost impact", "value": 1200, "unit": "EUR" },
        { "name": "Internal note", "value": "Ask the client first", "private": true }
      ],
      "links": [
        { "url": "https://docs.example.com/drawings/A-201.pdf", "label": "A-201", "kind": "document" },
        { "issue": { "source": "punch", "externalId": "P-0012" }, "label": "Raised punch item" }
      ] }
  ]
}
```

In a CSV the headers say the same: `rfi.Cost impact [number EUR]`, `rfi.Internal note [private]`, `link.A-201 [document]` and `issue.Raised punch item` (the cell is `punch:P-0012`). Types are number, date, yes/no, url, person and text.

- A **record link** is made from `source.recordUrl` (the dialog has a box for it): `{externalId}` and `{source}` are replaced. The link shows in Properties under **Links**. On a field page it is on the front of the issue card as **Open in** and the name of the system (`source.system`, else the name of the source).
- Links open in a new tab; only `https:`, `http:` and `mailto:` are links, and a link with a secret in its query (a token, key or signature) is refused. A link to another issue selects that issue, also when it comes from another list.
- **Private** properties and person properties stay in the viewer. They are not written to BCF, field pages, PDFs or reports. Person values are dropped unless **Keep people's names** is ticked.
- A second import of the same source replaces what the first import wrote and keeps what you added by hand. Tick **The file lists every issue of the source** (or set `source.complete`) to flag the issues the file no longer lists with the label `not-in-source`; **Close what the file no longer lists** closes them.
- **Several sources in one list.** One file can hold RFIs, punch items, work orders and inspections from different systems: list them in `sources` and give each issue its `source` (a CSV with typed headers has a `source` column). Each source has its own dedupe key, record link and `complete`. The dialog shows the sources and their counts, and the Source box becomes **Default source**, used by rows that name none.
- `estimate` on an issue is its work estimate (minutes or `PT45M`; CSV column `issue.estimate`), kept as the property `Issue.Estimate` and used by dispatch sheets.
- Two more anchors: `upstreamId` (the id in the source tree of the model) and `space` (a room name; the model must have geometry for the room).
- The export dialog has a **Links** box (on) for field pages and PDFs.

From the command line, for a converter author:

```
xray run issues.importSchema --param version=2 --param format=json-schema --out schema.json
xray run issues.importSchema --param version=2 --param format=csv-template --out template.csv
xray run issues.validateImport --param file=rfi.json
```

`issues.validateImport` imports nothing and needs no model. It prints each problem with its row and JSON pointer (a CSV: row and column) and exits with 1 when the file would be refused or an issue would be left out. The sample lists **FZK-Haus: RFI log**, **punch list** and **work orders** are three such files that link to each other. The details are in `docs-features/issue-import.md`.

## 15.4 Reports: PDF and CSV for a meeting

At the bottom of the Issues list, the collapsed block **Export report** has **Page size** (A4 or Letter, portrait) and
**Plan/Section images** (on by default), and two buttons: **PDF report (n)** and **CSV (n)**. The number is how many issues the
report holds. The report follows the list as it is filtered now: the status chip, the search, and the loaded model (issues of
other models are never in the list). The cover says which filter it was made with.

**PDF.**

- **Cover**: model and project name, date and author, the filter, counts (total, open, closed, and a bar for each status) and a
  table of issues. Each row links to the issue's page.
- **One page per issue**: title, status, priority, type, assignee, due date, labels, created and changed (with authors),
  description, the views (the snapshot with drawings burned in), the target elements (the first 24, then a count), and the
  comments with author names and dates. A long thread continues on further pages. The footer says `Page n of N`.
- **Plan and Section** beside the snapshot, for an issue whose view is tied to the model. They are rendered on the live canvas
  and then your camera, cut, hides and look are put back. With the option off, nothing is switched.

**CSV.** One file, one row per issue, with a **Comments** column holding every comment as `author (date): text` and a **Comment
count**. A spreadsheet opens one file as it is, and a second file of comments would have to be joined by hand. The file is UTF-8
with a byte order mark so that umlauts read right. Text that starts with `=`, `+`, `-` or `@` gets a leading apostrophe, so a
spreadsheet cannot run it as a formula.

File names are `xray-issues-<model>-<yyyymmdd-hhmm>.pdf` and `.csv`.

The reports carry comment authors on purpose: you export the file to hand it on. Names never go into share links, presets,
parameters or packed pages.

## 15.4a Overhead view: the pins on a plan

When a meeting is about where things are, not which issue is next, click **Plan & split** in the tool strip (or press `O`) and choose **Plan only**. It draws a plan from
above, north up: the model seen from above, each element as its outline in its own colour (a tank is a disc, a pipe a thin strip,
higher parts a little lighter and painted over lower ones, paving at grade very pale), the grid axes, and, if you switch
them on, the outlines and names of the units and cells. The pins are numbered like the pins in 3D and coloured by the colour rule you
set (Type unless you changed it), with a legend. Drag to pan, wheel or pinch to zoom, double-click to fit.

The bar keeps what you need all the time: the **Region**, **Split with 3D**, **Fit**, **Close** and a gear. The gear opens one panel with two groups, **View** (the filter, grid, units, cells, the look, select and clear area, Look from here, table columns) and **Export** (SVG, HTML and the HTML options). `Esc` or a click outside closes it.

Pick the **Region**: the whole model, a level, a unit or cell of the partitions, or the section box. To export less, open the gear and press **Draw export
area**, then drag a rectangle. A plain drag on the empty plan pans, as before. **Shift-drag** draws a selection box instead: the issues whose
pins are inside it become the selection (hold `Ctrl` or `Cmd` as well to add to it). The selected pins get a blue ring. While more than one issue is
selected the Issues list shows a checkbox on every row, and the Properties tab shows a summary: the count, and for status, priority, type and
assignee the value they all share or **mixed** with how many have each, and a menu per field that sets one value on all of them (the operator
`issue.bulkUpdate`). Picking one issue, or **Clear**, brings the single issue back. **Apply current filter** is on: the pins are the ones the Issues list and the pin
rules show. Turn it off to see every issue in the region.

**Export SVG** writes one picture with a title block (model, region, filter, date, counts per type) and the legend, ready for a
drawing set. **Export HTML** writes one file with that picture and a table of the issues that you can sort; hover a row to see its pin,
click a pin to jump to its row. It opens offline and loads nothing from the web. Under **Table columns** pick the properties to
add. Private properties, descriptions, comments and the names of people are never written; the assignee column appears only if you
allowed assignees in the Issues panel. Files are named `<model>-issues-<region>.svg` or `.html`.

**Split screen.** To see where an issue is and what it looks like, press **Split with 3D** in the bar (or choose **Split with 3D** under **Plan & split** in the tool strip, or run `issues.split` from the palette or a script). The plan moves beside the live 3D view, left and right on a computer, top and
bottom on a phone, with a divider you can drag; the share is remembered in your browser. Both show the same numbered pins, with one legend (the one in the 3D view). Select an issue
anywhere (in the plan, in 3D or in the Issues list) and it is highlighted in both with a pulsing ring: the 3D view flies to the issue's saved
viewpoint, or frames the element it is pinned to, and the plan puts it in the middle. Hold a pointer over a pin and the same pin is marked in the
other pane. A small camera with a cone on the plan shows where the 3D view is and where it looks, live. **Alt-click** the plan (or choose **Look
from here** in the gear and click) to stand there at eye height looking at the selected issue. **Escape** or **Close** brings the normal layout back.

**Details on the right.** On a computer the details of the selected issue show in the **Properties** tab of the right sidebar (there is no separate Issue tab). The Issues tree stays open for moving between issues, and selecting an issue in the tree, in the plan, on a pin in the 3D view, in Nearby or in the BCF list shows it in Properties: title, status and the other fields (editable), photos, views, comments, the linked elements (a collapsed **Linked elements** group with their properties and a **Select** button), **What's nearby** and the actions. A line over the tab says which one is shown, **Issue #12** or **Element ...**. When an element is selected as well, **Show element** and **Show issue** swap them. Selecting an element afterwards brings the element properties back; picking an issue brings the issue back. With no issue selected the tab is the element properties, as before. On a phone the details stay in the Issues bottom sheet.

**Script a round.** The Script tab can walk an inspector marker across the plan and the 3D view, from issue to issue, and examine and close them
in a simulation (`walk to issue it`, `examine issue it`, `complete issue it`); the plan and the 3D view move together in the split screen, and
no issue is changed. Chapter 23A.6. The sample sets (Issues > ⋯ > Load sample issues, on the process plant and the FZK-Haus) give a round something to visit.

**Groups.** Where pins overlap they merge into a bubble with a count, coloured as a pie by type, on the plan and in the 3D view alike. Tap a
bubble to zoom in to its issues (or to get a list when they are at one point). The selected pin never hides in a bubble. Above about 200 issues
the 3D view draws a points layer and does not group.

**HTML with a 3D picture.** Open **HTML options** before **Export HTML**. **3D picture of the area** (on) puts one render of the region beside
the plan, from a three-quarter view framed on the region or from your current view, in the Look you chose (by default the display mode you have), with the pins numbered and
coloured as on the plan; hovering or selecting a pin on the plan or a row of the table lights the same number in the picture. On a phone the two
stack. **Also a 3D shot per issue** (off) adds a picture for each issue; selecting a pin shows its shot, **Back to the area** returns, and
**Previous** and **Next** step through the table. The shot of an issue is a close-up, not the overview again: it is centred on the issue's element and shows about 5 m of its surroundings, in a three-quarter view from the side the element faces (the room side of a wall, door or window), with the element highlighted, the red ring at its pin and the neighbouring pins that are in view. In the Cutaway look the shot is cut 1.2 m above the floor of the issue's level, so the walls in front do not hide it. The same close-ups go into the PDF field sheet and the files of `--render`. An issue that has its own saved viewpoint keeps that view. The dialog shows the size it expects (for information: a file has no size limit, and the pictures are always drawn at 1280 x 800 for the area and 960 x 600 for a shot). Pictures show the model and the pin numbers only, never property values or names.
Only the viewer can make them: `xray run` has no renderer and writes the page without pictures.

**Look.** The **Look** choice in the bar says how the plan and the 3D pictures are drawn, in the words of the display modes: **Current** (the
mode the viewer is in now, the default), **Solid** (the plan as above), **Ghost** (pale translucent fills with thin outlines; the elements the
issues are anchored to stay solid), **X-ray** (dark ground, outlines only that build up where elements overlap, anchored elements brighter),
**Glow** (dark ground, everything dim, the anchored elements and the pins glow), **Cutaway** (only what starts below a cut, so roofs and upper
decks do not hide the rooms: the plan is cut 1.5 m above the floor of each issue's level, one plan per level when the issues are on several, and
each 3D close-up 1.2 m above the floor of its own issue's level; with no level, above the pin) and **See-through** (the outside of the building faded
and grey, the inside and the elements of the issues solid and highlighted: the outer walls and their windows and doors, and, when the studio's
See-through target is the whole shell, the roof and the exterior slabs; the opacity and colour loss are the studio's See-through settings, and with none
set the shell at 0.2 and 0.8; the dialog calls it **See-through: outer walls faded**). The plan in the dialog changes at once; the SVG, the HTML and the GPS page
use the same style, with light pins, labels, legend, scale bar and north arrow on the dark looks, and the title block names the look. For the
3D pictures the viewer switches to that mode while it draws (the issues' elements are in focus, so Glow lights them and Ghost keeps them solid)
and then puts back your mode, settings, selection and camera. On the command line: `--param look=glow` (current, solid, ghost, xray, glow,
cutaway, seethrough; `radiograph` is x-ray) and, for the cutaway, `--param cut=4.5` (metres, IFC z). There the plan is drawn; the 3D pictures need `--render` (below).

To make the same file without opening the viewer: `xray run issues.overhead --param region=level:Grade --param format=html model.ifc
--issues issues.bcfzip --out plan.html`. There the pins are all the issues of the BCF (or of a CSV or JSON list given as `--issues list.json`, imported on
the fly), coloured by type. For a **subset** add `--param where="Priority = 'High'"`, `--param near=#12 --param radius=15`, `--param region=bbox:0,0,40,25` (or part of one level: `--param region=level:Grade --param bbox=0,0,40,25`, or by grid lines: `--param grid=C-E/2-4`), and
`--param splitBy=level` for one file per level with an `index.html`; `xray batch jobs.json` makes many such files from one load. Lists from separate systems go in one run by giving `--issues` once per
list (`--issues rfi.json --issues punch.json --issues workorders.csv`, CSV or JSON only); each keeps the source of its own file. The recipes are in
chapter 32.4a. In a script, `export issues.overhead(...)` downloads the same files (23A.3).

**A map across several models.** `xray run issues.overhead --issues list.json a.ifc b.ifc c.ifc` (and `xray batch jobs.json --out d/ a.ifc b.ifc c.ifc`) loads the files as one
federated model, so the pages draw the footprints of every file and the issues may sit on elements of different files. The levels are merged by name and elevation: `region=level:X` and `splitBy=level` give one
page per level across the models, and levels of the same height that the files name differently ("Erdgeschoss" in one, "00 groundfloor" in another) each draw the whole floor. The title and the index name all the models, the
file name says `first-and-2-more`, and the page shows which model each issue is on: a Model column in the table, Model in the panel and a `model` field in the public data block (only when there are several
models). `where model = 'Hvac.ifc'` keeps the issues on one file. `--cache` keys on every file and its order.

**Dispatch: one task, the rest if there is time.** To send one person to do a necessary task and show the rest as opportunistic, give `dispatch`: a `where` filter that picks the task
issues among the subset (`--param "dispatch=Type = 'Fire damper' AND Status = 'Open'"`), a list of pin numbers (`dispatch="12, 15"`) or `ids:` and pin numbers, external ids or guids
(`dispatch=ids:PP-005`). The other issues of the subset within `dispatchRadius` metres in plan (default 15) of a task, on the level of that task unless `dispatchLevels=all`, are
**opportunistic**: everything else is left off the page, so the person sees the task and what is within reach of it. Task pins are drawn large and solid, opportunistic pins small and light, and the legend says
**Task** and **If time**. With `dispatchOrder=distance` the table lists the tasks first and then the others by their distance to the nearest task (the default is a walking route, below). It has a Distance column ("Task", "6 m from #12"; on the live map page the column is
From task, next to your own distance); the title reads "Task #12 — Fix fire damper (and 4 nearby if time)" (or "3 tasks (and 9 nearby if time)"); the plan frames the tasks and their radius, on the level of the
tasks when they share one. It works for SVG, HTML and GPS pages, with `since` rings, `bbox` and `grid`. `splitBy=task` makes one page per task, each with its own opportunistic set (a task near
another task keeps that one off its sheet: it has its own), named `<model>-task-12-<look>.html`, and the index lists the tasks and the if-time issues of each page. The public data block gives each issue a `role`
(`task` or `opportunistic`) and, for an opportunistic one, `distance` and `nearTask` (the `n` of the task). `dispatch` is also a job key of `xray batch`. It is refused when it matches no issue,
when the tasks have no pin, together with `near` (both pick issues by distance: use `dispatchRadius`), or with a `splitBy` other than `task`.

`dispatchAll=true` leaves nothing off: every other issue of the subset is "if time", at any distance and on any level. The walking order then takes all the tasks first and one route
through the rest after them: by priority (1, then high, medium or none, low; a number counts as it is), the shortest walk within each, and closed issues last. It is not used together with `dispatchRadius` or `dispatchLevels`.
`xray run issues.overhead --issues punch.json --param format=html --param "dispatch=Type = 'Fire damper'" --param splitBy=task --out crew/ plant.ifc` writes one sheet for each damper.
In the viewer, the export options of the plan (the gear) have the same: a **Tasks** box (a filter or pin numbers), **If time within ... m** with **any level**, and **task (one sheet each)** under Split by, **Order** (walking route or by distance) and **Time budget (min)**.

**Walking order and time.** By default (`dispatchOrder=walk`) the if-time issues of each task are put in a walking route that starts at the task: nearest neighbour first, then improved by 2-opt. A faint dotted line joins the stops. Its arrowheads point to the next stop and the dots drift that way (they stand still on a device set to reduce motion, and in print). The distances run **along the two directions of the building grid, not around walls, doors or stairs**, so read the order as a suggestion and the metres as a lower bound. With `dispatchLevels=all` a change of level counts as 30 m, so one level is finished before the route moves on where that is shorter. The route is a thin dashed line on the plan, each stop has its step ("Stop 3") beside the pin, and the table is in route order with a **Walk** column ("Stop 3 · 4 m": the place on the route and the walk to it). The title block gives the stops and the total walk ("about 38 m walk"). The times below are not shown on the page: they decide what fits a time budget, and they are in the public data block with where they come from. On a sheet with several tasks each task has its own route; one clock runs over the sheet, task after task in pin order, and the walk from the last stop to the next task is counted.

The work time of an issue always says where it comes from:

- **issue estimate**: from the issue itself. The property named by `estimateFrom=Set.Name`, else the property `Issue.Estimate`, which is what the top-level `estimate` of an `xray-issue-import/2` file (or a CSV column `issue.estimate`) becomes. Minutes (`45`) or an ISO 8601 duration (`PT45M`). A value that cannot be read is named in the log and pro forma is used.
- **pro forma**: otherwise a default by issue type. These are round planning figures, not measurements: RFI 10, Punch 20, Inspection 15, Work order 45, Defect 20, Clash 15, any other type 15 minutes. Override them with `proforma=Punch:30,RFI:5,*:20` (`*` is every other type).

Walking takes `walkSpeed` metres per second (default 1.0, a site pace; stairs and ladders are not modelled beyond the 30 m for each level). The data block totals task work, if-time work, walking and the total, and says how much of the work is pro forma and how much is issue estimate. With `timeBudget=240` (minutes) the route is followed in order and a stop is taken only if it, the walk on to the next task and all later tasks still fit; a stop that does not fit is skipped, and a later one that does may still be taken. Skipped stops are marked **Beyond budget**, listed after a cut line and left off the route; the title block says how many fit. The tasks are never dropped, also when they alone exceed the budget. The viewer's dialog has the order and the time budget; the pro forma table, `estimateFrom` and `walkSpeed` are parameters only (command line, scripts, job files).

**The properties panel and the layout of an HTML page.** Select a pin of the plan, a pin of the 3D picture or a table row and a panel opens on the right
with that issue: number, title, type, status, priority, level, area, position, description, dates, its property sets as key : value groups (each group
collapses) and its own 3D picture when the file has shots. Previous and Next follow the table's sort order; the left and right arrow keys or `[` and `]`
do the same, Escape closes the panel to a thin edge tab. The layout bar in the page header shows or hides the 2D plan, the 3D picture and the panel (one
always stays), the dividers drag (the panel is 240 to 480 px wide), Reset goes back to how the page started, and the layout is kept in the browser. On a
phone the panes stack and the panel is a bottom sheet. Without the people option the file holds no assignee, author, modifier or comment author and no
property whose name says a person (assignee, owner, inspector, reviewer, created by, contact, e-mail, phone), and never a token or key. Choose how the
page starts in the gear's Export group (**HTML page starts with**, **Properties panel**) or with `panes` (`both`, `plan`, `3d`) and `panel` (`open`,
`closed`, `none`; `none` leaves the panel and its data out) in `issues.overhead`, `issues.overheadBatch`, a job of jobs.json, `export issues.overhead(...)`
and `xray run ... --panes plan --panel open`.

**3D pictures and images from the command line.** Add `--render` (it needs Playwright with Chromium: `npm i -D playwright && npx playwright install chromium`)
and the HTML gets the 3D area picture exactly as the viewer's export makes it, with `--param shots=true` a picture per issue, and next to each file come
`<name>-3d.png` (the area picture with the pins burned in) and `<name>-split.png` (the plan and the 3D side by side, the pins in both, a title strip and the
legend once) for sending on, `<name>-shots/<n>.png` with the shots, and an `index.html` with a thumbnail of each split picture. Recipes, sizes (`width`, `height`,
`scale`), timings and limits are in chapter 32.4a.

**GPS page (HTML).** If the model knows where it is (IfcSite coordinates, IfcMapConversion, or a place you set under Settings > Map >
Align manually...), the **GPS page (HTML)** list in the bar turns the HTML export into a page for walking the site. There is no satellite
picture or map under the plan: the plan is the model seen from above, and the page gives you a compass and your walking direction.
Tick **GPS** and the file shows **You are here** (your phone's position as a dot with a circle for how sure it is), an **arrow on the dot
for the direction you are walking** and a short **trail** of your last 30 positions (kept in memory only), **Follow me**, and a **compass
rose** that turns with the way the phone faces (tap it or **Compass** to switch the compass on; an iPhone asks first). **Heading up**
turns the map so that the way you face is up, with pins and labels kept upright; it uses the compass, or your walking direction when
the phone has none. North up is the default. Without a compass the rose only shows north, taken from the model's location.
Select a pin or a row and the panel gives the distance and direction, such as **13.2 m SE**, with a red line on the plan. A **direction funnel** opens
from the dot the way you face: hold the phone flat and turn until the funnel is on the red line. It turns **green** when the issue is inside, and the
panel says **In the funnel: ahead of you** (the bar at the bottom: **13.2 m SE · ahead**). The funnel is as wide as the compass is unsure (when the phone says how sure it is). Without a compass
it opens the way you walk, and is fainter when you have stopped. On a phone the plan moves so that both you and the issue are in
view (up to 150 m apart). There is no turn by turn, because GPS on a site is not good enough for it: closer than GPS can tell, the
panel says **Close by: look around**. Where pins overlap they merge into a bubble with a count, coloured as a small pie by type; tap a
bubble to zoom in to its issues, or to list them when they share a point. The selected pin is never hidden in a bubble; the table and
**Next nearest open issue** stay per issue. **Directions** on every row opens the maps app. If the dot is not where you stand, stand at a
pin, select it and press **I'm at this pin**; at a second pin the rotation is corrected too. **Reset calibration** undoes it. The file
warns when the phone is only sure to 25 m or worse, when you are far from the site, when the browser refused the location, and when the
page is not on https (some browsers give no location to a file opened from disk: put it on an https address). The page makes **no network
request at all**: no map tiles, images, fonts or scripts from outside, and its security policy forbids them. Your position stays in the
page: it is never sent, stored or tracked. From the command line add `--param gps=true` (HTML only, located models only).

**Nearby: flip through the work near you.** Press **Nearby** on the live page (or in the viewer's own plan) and the issues within a radius
of an anchor come one at a time, nearest first (ties by priority, then number). The anchor is *you* (**Near me**, once the page has a fix)
or an issue (**Near this**: the issue shown now; it is also the anchor when there is no fix); the page says which is active and one tap
switches. Radius chips 10, 25, 50 and 100 m (25 to start), **Same level** (on by default when the anchor is an issue with a level), and the
count, "7 within 25 m". The page's own filter applies: only the issues of the export are in the list. **Prev** and **Next** are big buttons
(a bar at the bottom of a phone screen), a swipe left or right on the bar, the details sheet or the panel does the same, and so do the left
and right arrow keys and `[` and `]` on a computer; the ends wrap. Each step selects the issue, puts it in the middle of the map (the zoom
stays unless it was off the screen), rings its pin and shows "3 of 7" and the distance and compass direction from the anchor ("18 m NE"),
with "ahead" when the anchor is you and the issue is in the funnel. While you walk the list is sorted again only when the order really changes (by more than 3 m),
and the issue you are looking at stays selected. The distances are worked out in the page; the position is not stored, put in a URL or
written into any attribute. Choose the starting radius in the gear's Export group (**Nearby radius**, under GPS page) or with `nearby`
(5 to 500 m) in `issues.overhead`, `issues.overheadBatch`, a job of jobs.json, `export issues.overhead(...)` and `xray run ... --nearby 40`.

You can also choose the anchor pin yourself, without selecting it first: long-press a pin (a right-click on a computer) and choose **Work near #12
title**, or type its number in the **Near #** field. That issue is locked as the anchor while you flip: its pin has a double ring that is
different from the ring of the selected pin, and the label names it ("Near #12 Pump P-101A"). In the viewer the **What's nearby**
button in the issue details (below Find related...) opens the plan in Nearby on that issue, and the Properties tab and the dock follow each flip while the label stays.
`nearPin` (the pin number, as in the table) starts an exported page on that anchor: **Nearby starts near issue #** in the gear's Export group,
`nearPin` in `issues.overhead`, `issues.overheadBatch`, a job and `export issues.overhead(...)`, and `xray run ... --near-pin 12`.

**Site progress on the page.** With **Field progress for 4D** ticked in the gear's Export group (`progress`, `--progress`; a 4D plan from the 4D tab or `--progress-plan`), every
page form gets a **Site progress** block under the plan: select a pin, pick one of the activities near it, mark it Started, Installed or N %, and save a `.progress.json`. It works offline and
sends nothing (chapter 27B).

Nearby needs no GPS. In the office, select a pin (on the plan, in the 3D view, or in the Issues list) and press **What's nearby** (the
Nearby button of the plan, or the button in the issue details in Properties): that pin is the anchor, the distances are plan distances, and Same
level is on when the levels are known. Every exported page with a properties panel (the table page, with or without the 3D picture) has the
same button under the issue; the panel then shows a **Nearby** group with the five nearest (number, title, type, "12 m NE"), **Show all N
within R m**, the radius chips and Same level. A row, or Prev and Next, flips to that issue and the anchor stays. Tapping another pin on
the map only selects it: the button then reads **Re-centre here**, and only pressing it moves the anchor. The anchor has its own ring on
the plan and on the 3D picture.

Large models stay light: tiny parts are left out, equal outlines are drawn once, shapes of one colour and height share one path, and
above 6,000 shapes the smallest parts go first. The file's last line says how many elements became how many shapes.

**Status sync back.** With **Let crews mark issues done or constrained** ticked in the gear's Export group (`updates`, `--updates`; HTML with the properties panel), the
panel of an issue on the page has **Done**, **Not done**, **Constrained**, **Question**, **Clear** and a note of up to 500 characters. **Constrained** asks why: access, material, equipment, labour, earlier work not finished, design or information, permit, safety, weather or other. A badge shows on the pin and the row. The marks stay in
that browser and work offline; **Save updates** downloads `<page>-updates.json` (no name of a person, no network; to send them without a file, see 15.4d). Back in the office, drop the file on the viewer or
use **Import field updates…** in the add menu of the issues list: after a confirm that lists the counts, each matched issue gets the status Done, Open, Constrained or Question, `Constraint.Reason` when it is constrained, and a
**Field update** set in Properties. To update the systems the issues came from, `issues.importUpdates` writes one CSV and JSON per source (chapter 32).

## 15.4b Export for the field: a page or sheets for people on site

The way a person on site gets the issues is one command: **Export for the field...**. It is a full-width button at the top of the
Issues list (it reads **Export 3 selected for the field...** when issues are selected), a button in the selection bar, an entry in
the **...** menu and in the command palette (**Issues: Export for the field...**). It was always possible with the plan's gear
(Export group) and the PDF block at the bottom of the list; this dialog puts both in one place and runs the same operators
(`issues.overhead`, `issues.overheadBatch` and the new `issues.report`) underneath.

**Select the issues first (or not).** In the list, Ctrl-click (Cmd-click) toggles an issue, Shift-click picks the range from the last
click, **Select all shown** picks everything the filter shows and **Clear** empties the selection. The selection bar shows the count,
**Export for the field...**, **Set status...** (one status for all of them), and the property form for all of them. A Ctrl or Shift click on a pin in
the 3D view or on the plan adds it to the selection too. The script statements `select issues ...` and the operators `issues.select`
and `issues.selection` do the same.

**The dialog** follows the order in which you decide. The first screen fits a laptop without scrolling and has at most eight choices:

1. **Title** and **For**. The title is also the file name: "L2 walk" gives `L2-walk.html`, `L2-walk.pdf` and, for both or one page per level,
   `L2-walk.zip`. It starts as the model's name and the day. **For** has three cards: **Phone walk** (one HTML page that works offline), **Print pack**
   (PDF sheets, one per issue, with a summary) and **Both** (one zip).
2. **Which issues:** the selected issues (the start when there are some; with none the choice is off and says to select issues in the list first),
   the filtered list, all open issues, all issues, or **Near an issue** (same level, within N m of issue #). Every choice shows its count. A line under it
   says how many issues, what will be written, **about how big and how long** ("3 issues - one HTML page, about 180 KB, about 1 s"; the estimate is from
   the model's size and is a guide, not a limit), and previews the first six. A
   number that no issue has says so ("There is no issue #999 (the list has #1 to #20)"). When chosen issues have no pin ("#4, #9 have no pin and are
   left out of the page"), **Select them** picks just those. An issue without a level cannot be "same level": then every level counts.
3. **What it shows:** **3D pictures** (the viewer draws them from the loaded model while it exports, with its own renderer, and puts your view back
   afterwards; the page gets an overview of the area and a picture for each issue, the first 60; for the sheets, an issue with no stored snapshot gets a
   "Model view"), **GPS** (You are here and walking directions; needs a model with a location), **Photos** (one choice for the page and the sheets; on when
   a chosen issue has one) and **Captions next to the pins**: None, Number (the start), Number and title, or Custom (identifier, serial or element tag,
   tags, one property such as `Field.Area`). Captions that would cover each other are left out, the lowest priority first. People are never named unless
   you pick a person property on purpose; secrets, e-mail addresses and private properties are never printed.
4. **More options**, closed until you open it: the **Look of the plan and pictures** (Cutaway: each issue is cut just above its own level,
   so roofs and upper floors do not hide the rooms; As on screen; Solid; Ghost; X-ray; Glow); under **Page for the phone** what the page starts with, the
   details panel, **Compass rose**, **Turn the map the way I face**, **Next / Previous issue bar**, **Site progress marks** and **One page per level**; under
   **Sheets to print** the page size, the summary page and the plan of the pins around each issue.

A small **Preview** shows the plan of the chosen issues in the chosen look, as the page starts. **Choices that cannot work are switched off, with the reason
under them:** **Site progress marks** needs a 4D plan (open the 4D tab), **GPS** needs a model with a location (Settings > Map > Align manually), **Compass**,
**Turn the map** and the **Next / Previous issue bar** need GPS, **Photos** needs a chosen issue with a photo, and **One page per level** needs issues on more
than one level. So **Export** never ends in an error about one of them.

The choices are remembered in this browser **for each project**: the options, and the title when it is plain words (letters, digits, space, dot and dash);
never an issue or a name. A project you have not exported before starts with the last options of another one and its own title. **Export** downloads the
file; with several files you get one zip. While it works the dialog shows a progress bar and **Stop**: Stop ends the export within a second or two, saves
nothing and leaves the view, the selection and the display mode as they were.

**In a script:** `select issues within 10 m of issue 12 on the same level`, then
`export field "Level 2 walk" as html with gps, compass, nearby`. Scripts may run this export: it only reads and downloads. The 3D pictures are on
unless the `with` list says `no 3d` (the operator takes `pictures`: `none`, `area`, `issues` or `both`, and `modelViews` for the PDF). Another
form names the issues itself: `export field "Walk" for issues within 15 m of issue 12 on the same level as pdf`.

**The page: reading first.** The exported page is for seeing an issue in 2D and in 3D and reading it. Navigation and updating are behind one **⋯** button.
It opens in **Read** mode. On a phone the top bar is 40 px: the file title and **⋯**. The plan fills the
rest of the screen above a card, so the page never scrolls and nothing of the plan is under the card. With nothing selected the card is the **list**: the
head ("5 issues") and a few rows (a dot with the number, the title, the status); drag the grip up for more rows. Tap a pin or a row and the card shows
the issue as prose: the title (up to three lines), one line of type, status, priority and due date, a second line of level, place and (only when the
file was exported with names) the person it is assigned to, and the description in full. The property groups are behind **Details**. The card is as
tall as its text, at most half the screen, and scrolls inside itself; the grip makes it a one-line strip or opens it to full height; **×** goes back to the list
at the same place (it clears the selection). The plan refits to the room above the card until you pan or zoom it. Turned sideways, the plan keeps the left
part of the screen and the card (or the list) is the right column, with **⋯** in its header and no top bar. On a desktop the list is a column on the left,
the plan and the 3D picture sit side by side (the divider still drags), and the card is a 360 px column on the right that says "Select an issue: click a pin or a row"
at rest. The old toolbar rows, the Previous / Next buttons of the properties panel, and the floating **Sun**, **Fit** and **Locate** buttons are gone from view.
The compass rose is a small north arrow. Every target is at least 44 px and no text is under 12 px.

**Light, dark and Sun.** The page follows the phone: in dark mode every surface (top bar, list, card, **⋯** panel, buttons) turns dark with light text, in light mode it
is white with dark text. Body text is at least 7:1 against its background and the smaller grey text (type, status, list header) at least 4.5:1, in both. The plan and the
pictures stay light in both modes (they are drawn for a light ground), and the text on them (pin numbers, captions, the scale bar, the north arrow, **Rotate 3D** and the 3D
buttons) carries its own halo or chip, so it reads on any picture. **High contrast (sun)** is black on white with heavy outlines in either mode.

**Picture in picture.** When the file has a 3D picture, a phone shows the plan or the 3D picture on the stage and the other one in a small inset (104 by 78 px) at the
bottom left. Both are of the selected issue: the inset's 3D picture is the issue's own picture with a red ring at the issue, the inset's plan is the whole plan with the
issue ringed. One tap on the inset swaps them, keeping the issue and the card; the choice holds while you move from issue to issue. Turned sideways the same inset is used.
There is no inset on a desktop (the plan and the picture are side by side) and none when the file has no 3D picture. The inset is a still picture and never a second 3D
view: only one 3D canvas ever exists, and it pauses while the plan is on the stage.

**Rotate 3D.** On the 3D picture the pill **Rotate 3D** (bottom right) starts the interactive model when the file carries one. The camera frames the selected issue with its
room: far enough that about 5 m around it fit the pane (never closer than 8 m), so walls and openings stay in view, with a red ring at the issue. One **⋯** button (bottom right) is the only
control on the picture. Its panel has one button per **Level** when there are several, **Cut -** and **Cut +** (lower or raise the cut by half a metre), **Top** (from above),
**Reset** (all issues again) and **See through**. The panel stays open while you adjust; a tap outside it, **⋯** again or Esc closes it. **See through** shows what to see
through (**Outer walls**, **Shell**, or **Everything but the issue**) and one **Fade** slider that lowers the opacity and takes the colour out together; the elements of the
issues are never faded, the pins stay on top, and the faded parts are drawn after the solid ones. It is off when the page opens, and the page remembers what you left it at. To go back to
the plan tap the inset; the camera is kept. A caption that is only the pin's number is not drawn, because the pin shows it; captions with other text are.

**The ⋯ menu** (a sheet on a portrait phone, a popover elsewhere) holds the rest: **Update this walk** (a switch), **Where am I** (Locate: show me, follow me, heading up;
You are here; Nearby), **Fit the plan**, **High contrast (sun)**, the layout buttons (2D plan, 3D picture, Reset; desktop only), **Open in Maps (online)** (with an issue
selected) and **About this file** (the legend, site progress, privacy and the calibration). When marks are not yet sent and Update is off, **⋯** carries a red dot and
the first row says how many changes are not sent.

**Update mode.** The marking workflow is there when you turn on **Update this walk**, or open the file with `#update` at the end of its address (the office can
send the link that way). The choice is kept for that file on that device. In Update mode the card ends with **Your update** (the four marks, the note and
**Add photo**), and the Next bar, the "3 of 20 done" count, **Send** and the **To do** filter come back, as described below. A mark made in Update mode
stays when you switch back to Read; Read mode shows the mark badges but none of the buttons.
A page made with `updates` (the same four choices, saved as an updates file) has no Update mode: one way to report per page.

**One Next bar (Update mode).** The bar at the bottom has **Prev** and **Next** and one line between them. With a position fix and nothing selected it reads
**Nearest: #5** with **18 m** under it, and Next selects that issue; the next press goes to the next nearest open issue, and closed issues come last. If you
are far away it says so: **Nearest: #4** with **8006 km**, so the bar is never empty. Without a position Next walks every issue in level order and then
by number. Prev walks back, and both wrap around. The bar is part of Update mode; the older Nearby row is inside **⋯**.

**Marks on site, and Send.** With the option **People on site can mark and send back** (on by default, under the HTML options) the page lets a
person do four things to the selected issue (in Update mode): mark it **Done**, **Not done**, **Constrained** (choose why: access, material, permit...) or **Question**, add a **note** (typed or dictated),
and add a **photo** (the camera on a phone). The top bar counts "3 of 20 done" and "N changes not sent", and the **To do** filter above the list
hides what is marked. Marks, notes and photos are kept in the page on that device (browser storage and IndexedDB, keyed by the file) and are
still there after a reload or a closed tab. A constrained issue stays open; in the office its reason is the property `Constraint.Reason`. **Send** makes one file in the page, `<title>-field-<date>.bcfzip`, with Web Share (the share sheet:
mail, messages, files) where the phone offers it for files, and a download everywhere. The download is always there. Nothing is sent by the
page itself: it makes no request, and its security policy still allows none. After five unsent changes the page offers to send.

What the return file holds: for each issue you touched, the new status and the reason when it is constrained, one comment per mark and per note, and each photo as a picture of that
issue; one extra file, `xray-field.json`, says which page it came from and when it was exported. It never holds the device position or
coordinates. It holds no name unless the sender ticks **Add my name** in the Send sheet and types one (then it is kept in the page on that device; otherwise the author is "Field").
Photos are drawn again on a canvas at most 1,600 px wide and saved as JPEG, so no EXIF stays in them: the camera model, the time and any GPS
stamp of the photo are gone. (Photos that were attached in the office keep the metadata they came with; they are in the page already and
are not sent back.) Turn the option off and the page has no marks and no Send.

**The Nearby row.** On the exported page and in the viewer's plan, Nearby is one row: **Near #12 - 25 m - 7**, **Prev**, **3 of 7 - 18 m NE**,
**Next**. The first button opens the options (Near me, Near this, the radius chips, Same level) as a popover over the plan, so the strip never
takes more than a few percent of the plan's height and the plan and the 3D picture keep their share; the divider between them still drags.

**Picking several issues.** In the Issues list, **Ctrl/Cmd-click** toggles a row, **Shift-click** picks the range, and the selection bar offers
**Export**, **Select all**, **Set status** (for all picked at once) and **Clear**. **Ctrl/Cmd-click** or **Shift-click** on a pin in the 3D view or
on the plan toggles that issue in the same set. Each way of picking feeds **Export for the field**, whose first choice is "the selected issues".

**Pin captions on screen.** The **...** menu of the Issues list has **Pin captions: off/on** and, when on, the parts (**Number, Identifier, Tags, Title**).
The captions appear next to the pins in the 3D view and on the plan, never overlapping (the selected and urgent issues keep theirs when it is crowded),
and are the default of the export dialog.

### Photos: the camera button

There is no Photos tab: a photo belongs to an issue. The **camera button** (the toolbar, and the header of the Issues list) opens the camera on a
phone, with **Choose a file instead** beside it; on a computer it opens the file picker. After the shot you can **mark it up** (arrows, text; Skip keeps it
plain), then **Add to issue** asks where it goes: a list with the selected issue first, then the issues nearest to you, and **Create new issue**
(type a title or leave it; the issue is made with the photo attached). The photos stay in the issue's detail (**Properties**, or the Issues sheet on a phone),
and travel into the BCF, the exported page and the PDF sheets as before.

On the page, **High contrast (sun)** in the **⋯** menu (the floating Sun button is hidden) switches to black on white with heavy outlines, for bright light; it is remembered on that phone. Every
piece of text then has a contrast of at least 7 to 1, the pins are black with a white ring and number, and captions sit on a white label. Each PDF sheet ends
with an **On site** box to fill in by hand: tick boxes Done, Not done, Constrained and Question, three note lines, date and initials.

**Pictures and plan that show the issue.** With the Cutaway look each issue's 3D picture is cut 1.2 m above the floor of its own level (never under the pin;
a pin with no level is cut 1.5 m above itself), framed on the element or the pin with at least 7 m round it, and has a red ring at the pin. One issue on the
roof and one on the ground floor therefore each see their own level, and a high issue no longer switches the cut off for the others. The **plan** is cut at the
level too: the floor slab pale and the walls dark, with the elements of the issues outlined in red. When the issues are on two or more levels the page holds a
plan for each and shows the one of the selected issue (the lowest when nothing is selected). The pictures are 960 x 600 pixels (the overview 1280 x 800), whatever the number of issues. Each picture is stored in a block of its own in the file and is put in the page only when it is shown, so a page of 20 pictures opens with one
decoded. The size and time in the dialog are a guide (measured: 17 pictures of a house 339 KB, 20 pictures of the plant 1.8 MB); nothing is lowered or cut to make a file smaller.

With the See-through look the PDF's close-ups and site plans are drawn in it too (the operator parameter `look` of `issues.report`). On the PDF the sheet header and the cover table carry the **Level** (the cover is sorted by level, then by the order of the list); the picture of an issue with
no stored snapshot is the same close-up with the ring, and the site plan is drawn in the page's look, cut at the issue's level, beside it at half the width of the
sheet. Marking an issue by shape (a tick for done, a cross for cannot do) comes with the field marks and is not in this version.

**Interactive 3D on the page (optional).** Under **More options**, **Interactive 3D (adds about 0.3 MB)** puts a small 3D model into the page. It is off by default, and with it off the file is byte for byte what it was before. The model holds the parts round each issue: the parts the issue is pinned to at full detail, and everything within **Radius round each issue** (3, 5 or 10 m, default 5) on that issue's level, from 0.5 m under the floor up to 1.5 m above the pin. The model is packed into the file in a format of its own (about 2 bytes a triangle for the plant sample; each batch of parts says if it is outside), so the page still works offline and still asks the network for nothing. The size grows with the number of issues, and the file has no size limit. The model is kept to 150,000 triangles, and never above 300,000, because that is what a phone draws smoothly. When the parts do not fit, the export first simplifies, then drops small parts, then shrinks the radius, and the report says which step it took. The option needs a located model and the GPS box on, and it turns the 3D pictures on, because they are the poster the model opens from.

On the page, the 3D picture has a **Rotate 3D** button. Nothing of the viewer runs before it is tapped, so the page opens as fast as before. Drag to turn, two fingers to pan and zoom, tap a pin to select that issue (the plan, the list and the Next bar follow, and the camera flies there; with reduced motion it jumps). The **⋯** button holds the rest: **Cut -** and **Cut +** move the cut by 0.5 m, the level buttons set it to a level, **Top** looks down, **Reset** goes back to the whole area, **See through** fades the outside of the building (each part of the model is tagged as outside wall, outside roof or slab, or other when the file is made, so a file from before has only **Everything but the issue**), and the inset (or the picture under it) is the way back to the picture. The view draws only when something changes. If the phone has no WebGL, the button says **3D is not available on this phone** and the picture stays. If the phone drops the 3D context, the picture comes back with **Tap to try again**. The operator parameters are `model3d` (`none` or `near`) and `model3dRadius` on `issues.overhead`, `issues.overheadBatch` and `issues.exportField`.

**The issues as data for another app.** Every issue page (HTML and SVG, the panel page, the GPS page, the shots page, the field pages) carries one public data block, `xray-issues`, with each issue's guid, a key that survives a re-import, its source and external id, its place in IFC metres (and latitude and longitude on a GPS page), typed properties, links and pointers to its pictures. It holds exactly what the page shows: no private property, people only with the people opt-in, no comments. `xray extract page.html --out DIR` writes it as `issues.json` and decodes the pictures into `DIR/images/`. The format, examples in JavaScript and Python and the version policy are in `web/docs-features/issue-pages-data.md`; the schema is `web/public/schemas/xray-issues-page-1.schema.json`.

### Priority 1 first, and the panes of the page

**Priority 1 first, the rest if time** (under *More options*) is on when a chosen issue is priority 1. The open priority 1 issues, written as `1`, `P1`, `Priority 1`, `1 - Immediate`,
or with the word immediate, critical, urgent or emergency, are the tasks: the list of the page has them first under **Do now**, with large pins on the plan and in 3D. Every other issue
of the page is under **If time**: by priority, and the shortest walk within each priority, starting at the last task. The card of an issue says which it is, with the stop and the walk.
Due dates and work times do not change this order. The choice is off with its reason when no chosen issue is priority 1, or when all of them are.

Every pane can be resized. On a computer, drag the divider beside the list, beside the issue, or between the plan and the 3D picture (or focus it and use the left and right arrow keys).
The chevron on a side divider folds that column and brings it back; dragging it shut does the same, and a double click gives the usual width. On a phone, drag the grip of the list
or of the card to the height you want; on its side, the phone has one divider beside the issue. The page remembers the sizes in the browser, as numbers only.

## 15.4c Plan who does what

**Plan who does what...** (Issues list, the **...** menu, or the command palette) shares the issues the list shows out over people or zones, puts each
walk in order, and makes one page for each walk. Filter the list first to plan a part of it.

1. **Who.** Each kind of issue gets a team, such as QA for inspections and Foreman for punch items. Leave the team empty to leave that kind out. **A team
   of its own for each Discipline** turns QA into QA Mechanical, QA Civil and so on.
2. **How many.** **People**: each person of a team gets one walk. **Zones**: each team gets one walk in each zone; a zone is a level or a property such as
   Area. Also the hours of a walk and where it starts and ends.
3. **Times.** The standard minutes for each kind, and how much longer than the straight grid distance people have to walk. They are used to share out the
   work. They are never on the pages.
4. **What counts.** One plan, or a few to choose from between the least walking and the most even. **Order in each walk** decides whether priority 1
   goes first.
5. **Plans.** **Quick plan** shows the plans with their walks on the plan of the building. Click a walk to see it alone. Issues that did not fit are listed
   and grey. **Make the pages** saves a zip with a page for each walk and an index. A long walk becomes lists of about ten.

The line at the bottom counts the jobs, teams and walks and says what is left out and why: closed, constrained, without a position, without a team. The
settings are kept in this browser for each model. They are in no export and no link.

**What the plan saves.** The table under the plan holds it against the nominal way of working: people get up to 2 issues at a time at the site office, do them, and
come back for the next. The issues are handed out by priority and number, with the same people, hours and minutes of work.

| Column | Meaning |
|---|---|
| Jobs done | How many jobs fit in the hours |
| Sent out | How often somebody leaves with a list |
| On the way | Walking between jobs, and for the nominal way also the trips to the office |

Under **Times** you set how many are handed out at a time and the minutes there and back (30 is only a starting value: use what it takes on your site). The
first way out and the last way back are the same for both, so they are not counted as a trip. The table is for you: it is on no page and in no file.

When priority 1 jobs lead a list, they are **Do now** and the others **If time**. Otherwise the page is a plain numbered list. When the pages are made,
issues closed since the plan are left off, and you are told which ones moved.

**The next day.** Press **Read updates...** in the first step and choose what came back: the files of **Save updates**, the `.bcfzip` a page sends, or
the file of `xray responses apply`. Then:

| Reported | In the next plan |
|---|---|
| Done | Left out |
| Not done | Planned again |
| Constrained, or a question | Waits, in a list at the top with the reason and the note |
| Nothing | Planned again, because nobody said it was done |

Tick **Can go on** when the material is there or the question is answered. The issue becomes open again and is in the plan. Read in everything that came back
before you plan: work that was done but not reported is given out again.

**A stronger plan.** The quick plan is good, not the best there is. **Save problem** writes a file for a solver outside, and **Open solution...** reads what
it found. Every rule and every number of a solution is worked out again, and a plan that breaks a rule makes no pages. When the issues or settings have changed
since the problem was saved, choose the problem file and the solution together. The files hold issue keys, titles, places, kinds and priorities. They hold
no descriptions, comments, assignees or names. The formats and a kit for writing a solver are in `docs/design/dispatch-planner/`.

**From the command line:**

```
xray dispatch export --config settings.json --issues punch.json --out problem.json model.ifc
xray dispatch solve problem.json --out solution.json
xray dispatch solve problem.json --solver "python solve.py" --out solution.json
xray dispatch check problem.json solution.json --at-a-time 2 --trip 30
xray dispatch pages problem.json solution.json --plan plan-2 --issues punch.json --out crew/ model.ifc
```

For the next day, add what came back and what can go on. `--reported` can be given many times, so keep the files of all days. The issue list is not changed:

```
xray dispatch export --config settings.json --issues punch.json --reported monday.json --reported tuesday.bcfzip --go-on 12,15 --out problem.json model.ifc
```

`--solver` runs your program as `<command> problem.json solution.json`. The command comes from the command line only, never from a file. It is stopped when it
runs well past the time in the problem (`goals.max_seconds`, 60 seconds when absent). `check` ends with a line for the nominal way of working; `--at-a-time` and
`--trip` change it. `--effort` (1 to 100) makes the built-in planner try harder. The settings
file has the choices of the dialog; without it, each kind goes to its usual team with one person for 4 hours:

```json
{ "format": "xray-dispatch-config/1", "issues": "Area = 'Unit 100'",
  "teams": [{ "where": "type = 'Inspection'", "team": "QA", "by": "Discipline" }, { "where": "type = 'Punch'", "team": "Foreman" }],
  "divide": "people", "people": { "QA Civil": 2, "Foreman": 3 }, "shift_hours": 6, "start": "#12",
  "minutes": { "Inspection": 20 }, "walking": { "access_factor": 1.3, "zones": { "Rack tier 2": 1.5 } },
  "goal": "options", "order": "first", "list_size": 10 }
```

## 15.4d Updates sent straight to the office (optional)

A page brings its updates back as a file that somebody sends. It can also send them itself, to one address of yours. **This is off**: an exported page has no
way to send until you give it an address, from the command line.

```
xray serve --register ./register
xray responses add ./crew --register ./register --to https://updates.example.com
xray responses list --register ./register
xray responses apply --register ./register --out updates.bcfzip
```

1. **`xray serve`** takes in what the pages send and keeps it in a folder, the register. It speaks plain http on this computer, port 8787. Phones on site
   need a public https address that leads to it, such as a reverse proxy or a tunnel. Setting that up is yours to do.
2. **`responses add`** changes the pages in place: a page, or every page in a folder. It takes pages with update buttons (`updates=true`) and GPS pages with
   marks, from the viewer or the command line. Hand out the pages after this step. A page can send for 90 days (`--days`).
3. **On the phone**, **Send** shows how many updates and photos go and to which address. The person types their initials and can add a selfie. Then the page
   says **Received 14:02**. **Save file** still works.
4. **`responses list`** shows what came in. **`responses apply`** writes it to one file: `.bcfzip` with the photos for **Open BCF**, or `.json` for **Import
   field updates**. A response never changes an issue by itself.

**Without a signal** the updates stay on the phone and the page shows **1 update waiting**. They go when there is a signal and the page is open. A page that
is closed sends nothing. When the page can send no more, because its time is over or you stopped it with `responses revoke R-0001`, it says so and asks for
the file.

**Who can send.** Each page carries a secret token, so anybody who has the file can send with it. They can only add updates about the issues on that page. They
can not read or change anything. Initials and a selfie are a statement, not proof of who it was.

**What is kept.** `--signoff none`, `initials` or `initials+selfie` (the default) sets what is asked for. The selfie goes to the server only, never into a file
or an issue, and is deleted after 30 days (`--selfie-days`) while the server runs, or with `responses clean`. The table `responses.csv` has one row for each
update and does not say who signed. No position is sent. `responses verify` finds lines of the register that were changed or removed.

**Try it on the phones of your crew first.** It is tested in Chromium with pages opened from a file. It is not tested on a real iPhone or Android phone,
where a page opened from Mail or a chat app may not be allowed to send or to keep anything. Ask whoever is responsible for privacy before you use selfies.

## 15.4e Test a phone first

**Open the pages in a browser, not in the preview of an app.** On a real iPhone, the preview of a chat app gave a page no location and no compass, and a
saved file arrived nowhere. A live page notices this: it says so when the location is refused, and after **Download** it asks **It is there** or **It is not there**
before anything counts as sent. If it is not there, **Copy as text** gives the marks and notes to paste in a message (no photos). A preview that runs no scripts shows
**The buttons do not work here**.

**On an iPhone, plan for a web address.** An iPhone shows a page from Files or Mail in a preview, and gives its location only to a page with an https address. Put the
pages on a web server with https that your crew can reach, and send the link instead of the file. Who can open the address can read the page, so protect it if it is not public.

Phones differ in what they allow a page that was opened from a file. Find out before a crew depends on it:

```
xray phone-test --out phone-test.html
xray phone-test --out phone-test.html --to https://updates.example.com
```

Send the page to the phone **the way your crew gets its pages**, open it there, and do the steps in order. It takes about five minutes, outdoors. Test an
iPhone and an Android phone, and each app your crew uses to open a page.

| Step | What it finds out |
|---|---|
| Close it and open it again | Whether marks are still there |
| Photo and selfie | Whether the camera opens and the pictures are kept |
| Compass | Whether the page knows which way the phone points |
| Walk | Distance, moving time and speed; how good GPS is; whether the screen stays on; holes in the line |
| Back to a spot | How far off the distance and direction to a place are |
| File | Whether a `.bcfzip` can be shared or saved |
| Reach the office (only with `--to`) | Whether the phone reaches your server. It sends one empty message without a token, so nothing is kept there |

**Finding the way back.** Mark a spot, walk away, and follow the distance and the direction, such as **13.2 m SE**, with an arrow and the same direction funnel as on the live map page. There are no turns to follow,
because GPS on a site is not good enough for that. When you stand on the spot again, the page tells how many metres it thought you were away: that is
the real error. Close to a place it says **Look around**.

**The walk** is measured with the trembling of GPS taken out. In our simulated walks the distance was right within about 15% where the plain sum of the
fixes was two to four times too long; real phones are what this page is for. When GPS is too poor, it gives no speed. The line stops while the screen is off.

**Send the result** makes a text file with the findings and which phone and browser it was. It has no position, picture or name. The track is never kept or
sent: it is gone when the page is closed. If the page shows only **This app only shows the page; it does not run it**, X-ray pages do not work from that app.

## 15.5 Older files

Drawing sets from before the two-noun change could carry comments, a resolved flag, an assignee and a due date. A view has none
of those now, and nothing is lost. If the loaded model has such sets, the Views tab shows a banner: "N views have comments or a
status. Make issues of them?" **Yes, make issues** makes one issue for each. It takes the view's title, the note as the
description, status **Open** (if any drawing was open) or **Resolved**, the first assignee, the earliest due date, and each comment as an
issue comment with its original author and date. **Not now** hides the banner for the session. Until you convert them, the old
comments show read-only on the view under "Earlier comments and status".

## 15.6 Choices and limits

- **One view, at most one issue.** Making an issue of a view that is already in one is refused. Open that issue, or use **Add
  current view** inside it.
- **Not a copy.** The issue's picture is built from the view. Edit a drawing and the issue follows, in its snapshot and in the
  next export. **Update view** captures the issue's view again.
- **Removing a view that is in an issue asks first.** The issue keeps the camera view and loses the drawings. Deleting an issue
  leaves its views as loose views.
- In the detail you can change type, status, priority, assignee, due date, description and properties, and add comments. The detail has no box for the title of an existing issue, so write it well when you make the issue.
- Drawings and issues are kept in this browser, per model. Without IndexedDB (a private window) nothing is kept.

## 15.7 See also

Chapter 13 (views), chapter 14 (drawings), chapter 17 (BCF files), chapters 10 and 11 (the checks that raise issues), chapter 36 (operators: `issues.import`, `issues.importSchema`).
