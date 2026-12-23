# 32. xray-4d command line [P][D]

## 32.1 Why a command line

The schedule changes every week. If the film and the link report are made by clicking, they get made when someone has
time. If they are made by a command, they can be made every Monday by a machine, and the only human work left is
looking at what it found. The command line also reaches things the viewer's tab does not: a whole-job render with no browser window, and a full write of the schedule into a copy of the IFC.

### The idea

`xray-4d` is a Node program that runs the same steps as the 4D tab (chapters 24 to 27), one command per step. Every step
leaves a file that a person can open and correct, and every step is deterministic: the same inputs give the same files.
That is what makes a weekly run safe.

```
schedule (.xer, .xml, .csv or IFC) + model.ifc --link--> links.json (+ link-report.html, + model.4d.ifc)
links.json --plan--> build.4d.json --script--> film.xrayanim (editable)
                                   --render--> build.mp4
                                   --pack----> build.html (kiosk page, autoplay)
xray-4d all ... -o out/   every step in one run, stopping at the first failure
```

Run it from the `web/` folder of the repository (Node 22 needed):

```
node tools/xray-4d.mjs inspect schedule.xer      # or schedule.xml, schedule.csv, model.ifc
npm run 4d -- inspect schedule.xer --json
```

Every command has `--help`.

## 32.2 The commands

| Command | Does | Main output |
| --- | --- | --- |
| `inspect` | reads a schedule (XER, Microsoft Project XML, CSV or IFC) and reports on it | a text report, or JSON with `--json` |
| `link` | links activities to elements | `links.json`, optional report and IFC copy |
| `plan` | builds the 4D plan | `build.4d.json` |
| `script` | the director writes an editable script | `film.xrayanim` |
| `storyboard` | still frames of the film as a PDF | `board.pdf` |
| `render` | records the film headless, frame by frame | `build.mp4`, `.webm` or a PNG zip |
| `pack` | a single-file kiosk page that plays the film | `build.html` |
| `all` | link, plan, render and pack in one run | a folder |

Progress and warnings go to stderr, results to `-o`. For `link` and `plan`, leaving out `-o` writes to standard output.

### Try it: inspect the sample

1. From `web/`, run `node tools/xray-4d.mjs inspect public/samples/fzk-haus.xer`.
2. Read the report: project FZK-HAUS, data date 2027-05-19, 46 activities (40 tasks, 2 milestones, 4 finish milestones),
   64 relations, the code types Level, Trade and Phase with their values, the calendar with its holidays, and the WBS
   tree with the activity count of each node.
3. Add `--depth 3` to see more WBS levels. Add `--json` for a machine-readable summary (`xray-4d-inspect/1`).
4. Run it on `public/samples/fzk-haus.mspdi.xml` and `public/samples/fzk-haus.csv`: the `File` line names the format, and the project, data date and
   64 relations are the same. (The XML shows 60 activities because its 14 WBS summaries count as activities of type WBS summary.)

A file with several projects needs `--project NAME`; without it, the error lists them.

### inspect

`inspect schedule [--project NAME] [--depth N] [--json]`. The file may be a P6 `.xer`, a Microsoft Project XML, a CSV table or an
IFC with a work schedule (chapter 28.1A): the tool finds the format from the content and prints it on the `File` line (and as
`format` in the JSON). The P6 reader looks fields up by name, so a different P6 version with other column order still reads. It takes
UTF-8, or Windows-1252 as P6 and Excel write it. Data problems become warnings; only a file that is no schedule (exit 3 with the
message "not a schedule file"), or a project choice that cannot be made, stops the tool.

### link

```
xray-4d link model.ifc schedule --config map.4d.json [--assignments a.json] [--prior links.json]
             [--id-property P] [--min-coverage 0.9] [--project NAME] [--write-ifc out.ifc] [--report r.html] -o links.json
```

It uses the six tiers of chapter 26. Two files feed it besides the model and schedule:

- `--config` is the configuration (chapter 28). JSON only; a `.yaml` file is refused with exit 3.
- `--assignments` is the mapping tool's export. `--prior` keeps the accepted links of an earlier `links.json`.

The coverage (share of elements linked) is printed to stderr. Below `--min-coverage`, the files are still written and the
exit code is 4. That makes the exit code a gate for a pipeline without hiding the output.

### plan

```
xray-4d plan model.ifc schedule links.json --config map.4d.json [--view planned|actual|variance] [--baseline b.xer|.xml|.csv]
             [--window all|lookahead:6w|range:2027-05-01..2027-07-01] [--length 120s | --pace 1w=2s] [--write-ifc out.ifc]
             -o build.4d.json
```

More flags: `--explode auto|floor|off` (`floor` is each floor apart), `--fade S` (fade-in seconds), `--issues` (keep issue pins and drawings in
the film), `--zone-camera "Erdgeschoss=EG south"` (repeatable: a saved view for a storey; `--views views.json`, an export of the Views tab, checks
the names), `--legend on|off`, `--strip on|off` and `--no-temporary-works` (leave out the rules of chapter 27A). `xray-4d all` takes
`--no-temporary-works` too.

`--progress site.progress.json` (repeatable; the files are merged) lays site progress records (chapter 27B) over the schedule before the plan is
built. A line on standard error says what changed ("3 activities updated from site progress, 1 conflict") and each conflict is a warning line; the plan then
has `siteProgress` counts and the changed activities carry `site: true`. `xray-4d link --progress` adds the **Site progress** section to the link report;
`xray-4d all` passes it to both. A file that is not a progress file is an input error (exit 3).

The style comes from the configuration; flags override it. `--length` fits the film to a length. `--pace 1w=2s` fixes the
speed (one schedule week per 2 s). Give one of them, not both. `lookahead:6w` starts at the data date. A baseline in any
of the schedule formats is matched by activity ID and gives the reference side of the variance view (the viewer's **Baseline** button does the same).

### script

```
xray-4d script build.4d.json --model model.ifc [--style calm|dynamic] [--labels N] [--no-explode] [--no-section]
               [--explode auto|floor|off] [--fade S] [--verbose] [--name NAME] -o film.xrayanim [--notes notes.txt]
```

This is the director of chapter 27. The plan carries no geometry, so it needs `--model`: the IFC itself, or the sidecar
JSON. The notes file has one line per decision: time, date, and what and why. The script is compiled once before it is
written, as a check. If that check fails (a bug, since the director writes the script), add `--verbose` to print the technical block of
each error: the rule path of the grammar, what was found and expected, and the excerpt of the line.

### render and pack

```
xray-4d render model.ifc build.4d.json [--script film.xrayanim] [--size 1920x1080] [--fps 30] [--format mp4|webm|png] [--hud on|off] [--legend on|off] [--strip on|off] [--gantt off|strip|panel] [--inactive-desaturate N] [--temporary-works off|on|alpha:N] -o build.mp4
xray-4d pack   model.ifc build.4d.json [--script film.xrayanim] [--loop] [--title T] -o build.html
```

`render` needs Playwright with a Chromium (set `PLAYWRIGHT_MODULE` to its folder if it is not found). It packs the model and
plan into a temporary page with the same code as `xray-pack` (chapter 30), opens it in Chromium and runs the same
frame-by-frame exporter as the Script tab. The speed of the machine therefore does not change the video. `--fps` is a whole
number from 1 to 120. `png` writes a zip of frames. The last line on stdout is a JSON summary: file, frames, size, bytes,
milliseconds.

Without a GPU, the software renderer is slow. Measured on the FZK-Haus sample: 2 s at 320x180 and 12 fps in 12 s in all,
and 10 s at 640x360 and 24 fps in 54 s (about 0.2 s per frame). Larger sizes cost more.

A script with `param` lines takes `--param name=value` (repeatable), and `--use-dir folder` finds the libraries of its `use` lines (chapter 23A).

`--inactive-desaturate N` (0 to 100, default 0) greys the work that is not under way; `--temporary-works off|on|alpha:N` hides the temporary works, draws them as they are, or makes them see-through at N % opacity (`--no-temporary-works` is the same as `off`; the two together are refused). `plan` and `all` take both and keep them in the style of the plan. `--gantt off|strip|panel` sets the Gantt option of the film (27.6A; `panel` draws the chart under the picture). `--legend` and `--strip` switch the colour legend and the schedule strip of the film for this render. Both are on unless the plan says off.

`pack` is `xray-pack` with the plan, the autoplay and the kiosk options. The page plays itself, and a press or a wheel turn
stops it. `--loop` plays it again and again. If you give a script, its camera moves and captions are added to the plan's film.

### storyboard

```
xray-4d storyboard build.4d.json --model model.ifc [--every week|month|milestone|N] [--page A3|A4] [--cols 3]
                   [--script film.xrayanim] [--size 960x540] -o board.pdf
```

A PDF of still frames of the film (27A.2). It needs Playwright with Chromium, like `render`. `--every week` (default) takes a frame on the
first day of the window and every 7 days after; `month` the first of each month; `milestone` one per milestone; a number N spreads N frames evenly.
The last day is always the last frame, except for `milestone` and a number. At most 200 frames. `--page` is `A4` (default) or `A3`, landscape.
`--cols` is 1 to 8 (default 3). `--script` gives each frame its camera, as for `render`. The first frame is the start of the first work in the
model. The last line on stdout is a JSON summary (file, pages, frames, bytes). Exit code 5 when the render fails.

### all

```
xray-4d all model.ifc schedule --config map.4d.json -o out/ [--no-render] [--min-coverage 0.9] [--write-ifc]
            [--script F] [--view V] [--window W] [--length T] [--size S] [--fps N]
```

It writes `out/links.json`, `link-report.html`, `build.4d.json`, `build.mp4` and `build.html`, and `model.4d.ifc` with
`--write-ifc`. It stops at the first failing step with that step's exit code.

`all` does not run the director. Its steps are link, plan, render and pack. For a directed film, run `xray-4d script` first
and pass the file as `--script F`. `all` hands it to `render` and `pack`.

## 32.3 A weekly run

Every Monday: export the schedule from P6 as `schedule.xer`, then run this.

```
node tools/xray-4d.mjs all model.ifc schedule.xer --config map.4d.json -o out/ \
     --min-coverage 0.95 --view actual --window lookahead:6w --length 60s --size 1280x720 --write-ifc
```

Publish `out/build.mp4`, `out/build.html`, `out/link-report.html` and `out/model.4d.ifc`. The short look-ahead keeps the
render quick on a machine without a GPU. Exit code 4 fails the job when the model and schedule have drifted apart: someone
changed the schedule's codes, or the model lost its storeys. The remedy is a human one. Open `link-report.html`, then
update the configuration.

To keep human decisions across runs, pass `--prior links.json` (the file you reviewed and saved) to `link`, so accepted and
rejected links survive.

Exit codes:

| Code | Meaning |
| --- | --- |
| 0 | ok |
| 1 | unexpected internal error |
| 2 | usage: unknown command or option, missing file |
| 3 | input: file missing, unreadable or of the wrong kind; a project that cannot be chosen |
| 4 | link coverage below `--min-coverage` |
| 5 | render failure: no Playwright or Chromium, the viewer did not start, the export failed |

## 32.4 IFC write-back

`link --write-ifc` and `plan --write-ifc` write a copy of the model with the schedule in it. The original bytes are
untouched. One block is inserted before the final `ENDSEC;`. A second write replaces only the 4D part, and rewriting gives
the same bytes.

| Entity | Content |
| --- | --- |
| `IfcWorkSchedule` | one, named `Xray 4D`; project name, schedule hash, data date, first start and last finish, planned or actual |
| `IfcTask` | one per linked activity and role: task code, name, milestone flag, construction or demolition |
| `IfcTaskTime` | scheduled start and finish, actual start and finish when present, critical flag |
| `IfcRelAssignsToControl` | the work schedule controls its tasks |
| `IfcRelAssignsToProduct` | build: the element is the task's output |
| `IfcRelAssignsToProcess` | remove: the elements are inputs of the demolition task |
| `IfcRelSequence` and `IfcLagTime` | logic between two written tasks: FS, SS, FF, SF and the lag |

An activity with no linked element in the file gets no task. IFC2X3 has no `IfcTaskTime`, so the command warns and skips
the IFC copy, and writes the other outputs. Use IFC4 or IFC4X3.

Reading back is automatic. `link` reads the model's own task assignments and treats them as native links with confidence 1.
A file written by `--write-ifc` links natively again, with no configuration of its own: `link` still needs a `--config` file, but one with empty
`schedule` and `model` sections (`{"schema":"xray-4d-config/1","schedule":{},"model":{}}`) is enough.

## 32.4a Field packs from the command line

The other command line, `xray` (`node tools/xray.mjs`, the operators of chapter 36 without a viewer), makes the issue pictures of chapter 15
in bulk: load a list once, render subsets of it, write files a site team can open on a phone. Nothing is typed into the viewer and the model
is read once per command.

### Try it: a pack per level

```
node tools/xray.mjs run issues.overhead --param format=html --param look=glow --param splitBy=level \
     --param "where=Status = 'Open' AND Priority IN ('High', 'Critical')" \
     --issues web/public/samples/process-plant-punch.json --out packs/ models/Process-Plant.ifc
```

`--issues` takes a **BCF zip**, or a **CSV or JSON list** in the import format (chapter 15.2): the list is imported on the fly into an empty
issue list (the summary of the import goes to standard error, like `issues.import`), so "load a list, render subsets" is one command.
`--issues-param tagProp=Pset.Tag` (or `unit`, `frame`, `mapping`) sets parameters of the import. Nothing is written for the list itself.
The run above writes into `packs/` one file per level, named `<model>-<level>-<look>.html` (`Process-Plant-Grade-glow.html`, ...), an
`index.html` that links them with the number of issues in each, and `result.json`. Every file is self-contained and makes no network request.
`--out` must then be a folder (end it with `/`).


### Try it: a field export of the issues within 15 m of issue 12

```
node tools/xray.mjs run issues.exportField --param "near=#12" --param radius=15 --param sameLevel=true \
     --param format=html --param captions=number --param captions=title --param name="Level 2 walk" \
     --issues web/public/samples/process-plant-punch.json --out packs/ models/Process-Plant.ifc
```

It is the same operator as the **Export for the field...** dialog (chapter 15.4b), so it writes one HTML page (or PDF sheets, or a zip of both) for just those issues.

### Marking progress on site: `--progress`

For a 4D job, the pack can carry a **Site progress** block (chapter 27B): on the phone a person taps a pin, picks one of the activities near it and marks it Started,
Installed or N %, offline, and saves a `.progress.json`. The block takes its activities from a 4D plan file:

```
node tools/xray.mjs run issues.overhead --param format=html --param gps=true --progress --progress-plan build.4d.json \
     --issues punch.json --out packs/ models/Haus.ifc
```

`--progress-plan FILE` (parameter `progressPlan`) alone implies `--progress` (parameter `progress`, also a job field). The page holds the activity codes, names and
dates of the plan, and no more of the schedule. `xray-4d plan --progress file` reads the files the phones saved.

### Status sync back: `--updates` and `issues.importUpdates`

A page made with `--param updates=true` (or `--updates`, or `"updates": true` in a job) lets the crew mark issues Done, Not done, Constrained (with a reason) or Question and save
`<page>-updates.json`. Merge the files of the day into one table per source system:

```bash
node tools/xray.mjs run issues.overhead --param format=html --param updates=true --issues list.json --out crew.html models/Process-Plant.ifc

node tools/xray.mjs run issues.importUpdates --param file=crew-a-updates.json --param file=crew-b-updates.json \
  --param statusMap=done:Closed,constrained:"On hold",question:"Needs info" --issues list.json --out updates/ models/Process-Plant.ifc
```

`updates/` gets `updates-<source>.csv` and `.json` (`updates-unsourced.*` for issues with no source) and `updates-summary.json` with the matched count, the unknown keys
and the conflicts (different statuses of one issue; the latest wins). The format and its limits: `web/docs-features/issue-updates.md`.

### Which issues, and which part of the plan

| Parameter | Keeps | Example |
|---|---|---|
| `where` | the issues that pass an issue query (chapter 8, 15): `Type`, `Status`, `Priority`, `Level`, `unit`, `Set.Prop` | `where="Priority = 'High' AND Field.Area = 'North'"` |
| `near`, `radius` | the issues within `radius` metres, in plan, of an issue (`#12`, `ABC-123`), an element (tag, name, GlobalId) or a point `x,y,z` | `near=P-101A radius=15` |
| `sameLevel` | with `near`: only the level of the reference | `near=#12 radius=20 sameLevel=true` |
| `region` | the part of the plan: `model`, `level:<storey>`, `cell:<scheme>/<key>`, `bbox:x0,y0,x1,y1` (IFC metres) | `region=bbox:0,0,40,25` |
| `bbox` | a rectangle on top of the region, `x0,y0,x1,y1` (IFC metres): part of one level, or each level page of `splitBy=level` cut to it. In a job also `[x0, y0, x1, y1]` | `region=level:Grade bbox=0,0,30,30` |
| `grid` | the area between grid lines (IfcGrid in the file): `A-C/1-4`, or `A-C` for the whole length the other way; `<grid name>:A-C/1-4` when there are several grids. Elements that overlap it and issues inside it or within 0.3 m of its edge. Not with `bbox` | `region=level:Grade grid=C-E/2-4` |
| `splitBy` | one file per value of `level`, `unit`, `part`, `type`, `priority`, `status` or a property such as `Field.Area` | `splitBy=priority` |
| `title`, `fileName` | the title of the page; a name template `{model} {region} {group} {look} {job} {n}` | `fileName="{model}-{group}-open"` |

`where` and `near` combine (both must hold), on top of the region. With `near` the plan shows the square around the point; with `bbox` too, where the square and the area overlap. A property that a
template marks private (a person) is refused as a `splitBy` and its name is left out of the title block. The files hold no person names and no keys.

More recipes:

```
# the open items within 15 m of a tag, on its own level, as one HTML (add --param gps=true for a model with a location: the walking page)
node tools/xray.mjs run issues.overhead --param format=html --param near=P-101A --param radius=15 \
     --param sameLevel=true --param "where=Status = 'Open'" --issues punch.json --out p101a.html models/Process-Plant.ifc

# an area cut from the plan (x0,y0,x1,y1), as SVG, with a title
node tools/xray.mjs run issues.overhead --param region=bbox:0,0,40,25 --param title="Pump bay" --issues punch.bcfzip --out bay.svg models/Process-Plant.ifc

# part of one level: the Grade level, cut to an area
node tools/xray.mjs run issues.overhead --param region=level:Grade --param bbox=0,0,30,30 --param format=html --issues punch.json --out grade-sw.html models/Process-Plant.ifc

# the bays between grid lines C-E and 2-4 of one level
node tools/xray.mjs run issues.overhead --param region=level:Grade --param grid=C-E/2-4 --param format=html --issues punch.json --out c-e.html model.ifc

# one HTML per contractor-area value
node tools/xray.mjs run issues.overhead --param format=html --param splitBy=Field.Area --issues punch.json --out areas/ models/Process-Plant.ifc
```

### Many files from one load: a job file

When a weekly pack has many parts, write them down once. A job file is a JSON list of jobs, or `{ "defaults": {...}, "jobs": [...] }` where each job takes
the defaults it does not set. A job has the parameters above plus `name`, `look`, `format`, `gps`, `props`, `cut`, `panes`, `panel`, `nearby`, `nearPin` and `changedOnly` (and, with `--render`, `render`, `png`, `width`, `height`, `scale`, `shots`, `shotLimit`):

```
{ "defaults": { "format": "html", "look": "ghost" },
  "jobs": [
    { "name": "open-high", "where": "Status = 'Open' AND Priority IN ('High', 'Critical')" },
    { "name": "p101a",     "near": "P-101A", "radius": 15, "sameLevel": true, "title": "Around P-101A" },
    { "name": "bay",       "region": "bbox:0,0,40,25" },
    { "name": "by-level",  "splitBy": "level", "look": "glow" }
  ] }
```

```
node tools/xray.mjs batch jobs.json --issues punch.json --out packs/ models/Process-Plant.ifc
```

`batch` is short for `run issues.overheadBatch --param jobsFile=jobs.json`. The model, the issues and the plan are read once; each job writes its
files (`<model>-<job>-<look>.html`, with the group between job and look for a `splitBy`), and one `index.html` lists everything with the counts.
A fault in the job file is named by its position (`jobs[1].radius: expected number`) and the exit code is 1. In the viewer, the same operator is in
the palette, and `export issues.overhead(...)` in a script (chapter 23A.3) downloads one file or one zip.

A job may carry `dispatch` (a where filter or a list of issue numbers that picks the must-do tasks), `dispatchRadius` (metres, default 15) and `dispatchLevels` (`same` or `all`); with `splitBy: "task"` the job writes one page per
task, each with its tasks large and the issues within the radius as "if time" (chapter 15). The job (or `defaults`) may also set `dispatchOrder` (`walk`, the default, or `distance`) and, for the walking order, `timeBudget` (minutes), `proforma` (`"Punch:30,*:20"`), `estimateFrom` (`Set.Name`) and `walkSpeed` (metres per second); the order is a straight-line one, not a path around walls. For example `{ "name": "dampers", "dispatch": "Type = 'Fire damper'", "dispatchRadius": 20, "splitBy": "task", "format": "html" }`.
A job file with several models is run the same way: `xray batch jobs.json --out d/ a.ifc b.ifc c.ifc` loads the files as one federated model, so the levels and the footprints of all of them are on the pages and the index names every model (chapter 15).

### Run again when a file changes: `--watch`

While you edit the jobs file or an issue list, `--watch` keeps the pack up to date:

```
node tools/xray.mjs batch jobs.json --issues punch.json --out packs/ --watch models/Process-Plant.ifc
```

It runs the batch once, then again each time the jobs file, an `--issues` file, a `--since` file or a model file changes. An editor that saves by writing a new file and renaming it over the old one is seen too, and changes within half a second of each other make one run. The model stays loaded between runs and is read again only when a model file changed (so an edited list reruns in a fraction of the first run's time); the jobs file and the lists are read afresh every run. Each run prints one line, and the files go to the same `--out` as without `--watch`:

```
[14:02:11] run 1: 3 files written, 81 issues, 6120 ms
[14:03:40] run 2: 3 files written, 79 issues, 540 ms
[14:04:02] run 3 failed (12 ms): jobs[1].radius: expected number
```

A run that fails prints the refusal, as the plain command would, and the watch goes on; fix the file and save. Ctrl-C ends it with exit code 0. `--watch` needs `--out` and is refused with `--json`. A `--since` folder that is also `--out` is not watched (every run writes it). `--cache` and `--render` work as usual; the cache stays off unless given.

### A cache between runs: `--cache`

Reading a large IFC is most of the time of a weekly `batch`. `--cache DIR` (on `run` and `batch`, or the environment variable `XRAY_CACHE_DIR`) keeps what the
load made in `DIR`, keyed by the file's bytes and name and by the build of the tool, so the next run of the same file skips the load: stderr says
`[cache] stored <file>` or `[cache] hit <file>`, and the pages are the same. It is off unless you give it, and nothing but the model is cached (not the issues). An entry that
cannot be read (old, cut short, another build) is ignored and rewritten. The entries hold the model's properties and geometry, like the IFC itself: the folder is
local (created private, mode 0700, files 0600), and must not be shared or committed. Entries of older builds stay until you delete the folder.

### What is new since the last pack: `--since`

A crew that gets a pack every week wants to see what changed since the one it has. Every `batch` writes `issues-state.json` next to `index.html`
(inside the zip in the viewer): for each issue its key, number, title, type, status, a hash of what the page shows of it, and the page files it is on. Nothing else:
no private property, no person, no link, no token. Keep the folder of last week's pack, and name it next week:

```
node tools/xray.mjs batch jobs.json --issues punch-week2.json --since packs-week1/ --out packs-week2/ models/Process-Plant.ifc
```

`--since` takes the `issues-state.json` or its folder, on `batch` and on `run issues.overhead`. Issues are matched by their source and external id
(a list that is imported again has new GUIDs; without an external id the GUID is the key), so a re-imported list compares correctly. Each page then shows

- a ring round the pin: solid for **new**, dashed for **changed** (what the page shows of it is not what it showed: the status, the title, the place, a
  property column, the position by more than 0.1 m); the table has a sortable **Since** column (`New`, `Changed`, `Changed (was Open)`);
- the line `Since 2026-12-01: 3 new · 2 changed · 1 no longer listed` in the title block, and a checkbox **New and changed only** that hides the rest;
- under the table the issues **no longer listed** on that page (number, title, last status);
- in `index.html` the counts New, Changed and Gone for each file, and in the result `value.since` with the totals.

`--changed-only` (or `"changedOnly": true` in a job) keeps only the new and changed issues on the page; it needs `--since`. Compare like with like: a page
with other property columns or no properties panel shows other things, so keep the job file between weeks (the same file names are compared with each
other). A file that is not an `issues-state.json` is refused; a different model name is only noted. Without `--since` the pages are as before.

### 3D pictures and PNG files: `--render`

Without `--render` the command line has no renderer, so the files hold the plan and the table. With `--render` it starts a headless Chromium once,
opens the viewer in it, loads the same IFC from disk and draws the pictures with the code of the viewer's own HTML export (`renderShots`: the 3/4
view framed on the region, the look you chose, a dark sky for x-ray and glow, the elements of the issues in focus), so a file made here matches one
exported from the gear panel. `run issues.overhead` and `batch` take it, and a job of a job file can say `"render": true` or `false`.

```
node tools/xray.mjs run issues.overhead --render --param format=html --param look=glow --param splitBy=level \
     --param "where=Status = 'Open' AND Priority IN ('High', 'Critical')" \
     --issues web/public/samples/process-plant-punch.json --out packs/ models/Process-Plant.ifc

node tools/xray.mjs run issues.overhead --render --param format=html --param look=ghost --param shots=true \
     --param near=#1 --param radius=6 --issues web/public/samples/fzk-haus-punch.json --out house/ models/AC20-FZK-Haus.ifc
```

Next to each file (`<base>` is its name without the extension) `--render` writes:

| File | What |
|---|---|
| `<base>.html` | the plan and table with the 3D area picture beside it, the pin numbers over it, and, with `shots`, a picture per issue (select a pin to see it) |
| `<base>-3d.png` | the area picture, 1600 x 1000, the numbered pins burned into the pixels |
| `<base>-split.png` | the plan and the 3D picture side by side, the pins in both, a title strip (model, region, subset, date, look, count) and the legend once |
| `<base>-shots/<n>.png` | with `shots=true`: the picture of the issue with pin number `n`, 960 x 600, its pin and its neighbours burned in |
| `index.html` | (`splitBy`, `batch`) a thumbnail of each split picture next to its link, and links to the two PNG files; the thumbnails are inside the file |

With `format=svg` the SVG is written and the PNG files with it. With one file and `--out plan.html` the pictures take its name (`plan-3d.png`,
`plan-split.png`, `plan-shots/`). The PNG and HTML files are self-contained; nothing is fetched from a network.

| Parameter | Default | Meaning |
|---|---|---|
| `render` | off (`--render` sets it) | draw the 3D pictures; in a job file, per job (`--render` is the default of the jobs that do not say) |
| `png` | true | write the PNG files; `false`: only the pictures inside the HTML |
| `width`, `height` | 1600, 1000 | size of `-3d.png` and `-split.png` in pixels (320 to 4096) |
| `scale` | 1 | 1 or 2: with 2 the PNG files have twice the pixels (3200 x 2000); a machine without a GPU draws that slowly |
| `shots` | false | also a 3D picture of each issue |
| `shotLimit` | 60 | at most this many issues get a picture (the first pins of the file) |

**What it needs.** Playwright with Chromium, which is not a dependency of the package: `npm i -D playwright && npx playwright install chromium`
(a global install is found too; `PLAYWRIGHT_MODULE` names one). Without it `--render` stops with exit code 2 and that line, before the model is read and
with nothing written. The viewer it draws with is, in this order: `--viewer FILE` (or `XRAY_VIEWER`), the single file made by `cd web && npm run bundle`
(`web/dist-single/xray-viewer.html`, opened from `file://`) when it is newer than the sources, the `xray-viewer.html` of the repository when it has the
render hook, else a Vite dev server that `xray` starts and stops itself (about 3 seconds more). Nothing is downloaded. The log on standard error says which.

**How long.** Measured on a machine without a GPU (software GL), including the browser start: the process plant, four levels, glow, the open High and
Critical issues: 31 s in all (3 s for the browser, 3 s to open the model, 5 to 6 s of 3D per file, under half a second per PNG). The FZK-Haus, 13 issues,
ghost, with `shots=true`: 16 s (11 s for the area picture, the split picture and the 13 shots). The model is opened in the browser once per command,
and each file or job reuses it. Progress and timings per file go to standard error as `[render]` lines.

### Limits and gotchas

- With `--render` the pictures need a browser; without it there is no renderer and the files hold the plan and the table. The viewer's own export
  is in the gear panel (chapter 15).
- A picture of an issue frames its anchored element or its pin; the camera saved in a BCF viewpoint is used by the viewer's export and not by the
  command line.
- Pins are the issues that have a position. An issue without a pin is counted in the title block and is not drawn.
- `splitBy` makes one file per value present among the issues that pass `where` and `near`; an issue shows in exactly one file of a split, but the same
  issue may be in several jobs. `splitBy=level` on the whole model draws the plan of each level itself.
- `--out` as a folder also gets `result.json` and `selection.json`, like every `xray run`.

## 32.5 Limits and gotchas

- The configuration is JSON. There is no YAML parser.
- The TypeScript reader is bundled on first use into a file that is not committed; it is rebuilt when `web/src/schedule` is
  newer. The first run takes a few seconds longer.
- `render` needs Playwright and a Chromium. Without them the exit code is 5.
- The viewer's 4D tab and the command line share the pure code but not the browser storage. Move work between them with the
  files of chapter 28.

## See also

- Chapter 26: the linking rules. Chapter 27: what the film shows.
- Chapter 30: `xray-pack`. Chapter 33: an agent that does the same work with a person's review.
