# Status sync back: `xray-issue-updates/2`

A field page made with `updates` lets a crew mark issues **Done**, **Not done**, **Constrained** (with a reason) or **Question**, with a short note. Only Done closes an issue. The page saves the marks as `<page>-updates.json`. The office reads that file back into the viewer or turns it into one table per source system.

- Schema: `web/public/schemas/xray-issue-updates-2.schema.json` (JSON Schema 2020-12). Version 1 is still read: see below.
- Made by: `web/src/issues/overheadUpdates.ts` (the page). Read by: `web/src/issues/updates.ts`.

## On the page

- Make it: the parameter `updates=true` of `issues.overhead` (a job key of `xray batch`, or `--updates`), or **Let crews mark issues done or constrained** in the export dialog. It needs format `html` and the properties panel (`panel` = `closed` or `open`).
- Select an issue. The panel has **Done**, **Not done**, **Constrained**, **Question**, **Clear** and a note of up to 500 characters. **Constrained** asks why; the mark is made when a reason is chosen. A badge shows on the pin and the row.
- The marks are kept in the browser's storage for that page (page id and issue key). Each page made has its own id, so a new page never shows the marks of an older one. Without storage the page still works and says to save before closing.
- **Save updates** (under the panes, and in the panel) downloads the file. The page makes no network request.

## The file

```json
{
  "format": "xray-issue-updates/2",
  "page": { "title": "Plant: issues, whole model", "made": "2026-12-22T07:10:00.000Z", "model": "Plant", "viewer": 64 },
  "made": "2026-12-22T15:40:12.000Z",
  "updates": [
    { "key": "rfi:rfi-0042", "source": "rfi", "externalId": "RFI-0042", "guid": "3f0c...", "n": 4,
      "status": "constrained", "reason": "material", "note": "Door delivered in the wrong size", "at": "2026-12-22T11:02:41.000Z" }
  ]
}
```

`key` is `source:externalId` in lower case when the issue has an external id, else `guid:<guid>`. `status` is `done`, `notdone`, `constrained` or `question`. `reason` comes with `constrained` and only with it: `access`, `material`, `equipment`, `labour`, `earlier-work`, `design`, `permit`, `safety`, `weather` or `other`. `viewer` is the version of X-ray that made the page. There is no name of a person: a file with any other key is refused.

The file is checked before use: at most 5 MB and 10,000 entries, only known keys and statuses, note length, ISO times, one entry per issue. A problem is reported with its JSON pointer (`/updates/3/status: must be one of done, notdone, constrained, question`), never with the value.

**Version 1** (pages made before v64) had `done`, `blocked` and `info`, and no reason. Such a file is read as `done`, `constrained` without a reason, and `question`.

## Back into the viewer

Drop the file on the page, or use **Import field updates…** in the issues list's add menu. A confirm lists the counts. Each matched issue gets the status Done, Open, Constrained or Question and a **Field update** set (status, note, time) in Properties. A constrained issue also gets the property `Constraint.Reason`, which can be used to filter, group and count; a later update that is not constrained clears it. An issue that already holds a later mark is left as it is.

## Back to the source systems

```bash
node tools/xray.mjs run issues.importUpdates \
  --param file=anna-updates.json --param file=ben-updates.json \
  --param statusMap=done:Closed,constrained:"On hold",question:"Needs info" \
  --issues list.json --out updates/ models/Plant.ifc
```

Files are merged: the latest `at` of an issue wins, and different statuses of one issue are listed as conflicts. For each source system the run writes `updates-<source>.csv` and `.json` (issues with no source: `updates-unsourced.*`), with `externalId`, `status`, `note`, `at`, `recordUrl`, `guid`, `matched` and `reason`, and `updates-summary.json` (matched, unknown keys, conflicts).

`--issues` is optional. With it the entries are matched to the list, `recordUrl` is the record link of the issue (from `source.recordUrl` of the import) and `unknown` lists the entries that are not in the list. A CSV or JSON list needs the model; a `.bcfzip` does not. Entries that are not in the list are still written, with `matched` = `no`: look at them before loading a table into a system.

CSV cells are quoted, and a cell that starts with `=`, `+`, `-`, `@`, a tab or a line break gets a `'` in front so a spreadsheet does not run it. The `.json` files hold the text as written.

On the live map page the **Update this walk** mode (marks and photos sent back as BCF) is off when the page has these updates, so a crew has one way to report. Both ways have the same choices and reasons. The BCF file carries them in `xray-field.json` (`updates`: guid, status, reason, note, time).
