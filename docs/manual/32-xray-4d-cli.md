# 32. xray-4d command line [P][D]

## 32.1 Why a command line

The schedule changes every week. If the film and the link report are made by clicking, they get made when someone has
time. If they are made by a command, they can be made every Monday by a machine, and the only human work left is
looking at what it found. The command line also reaches things the viewer's tab does not: a baseline schedule, a
whole-job render with no browser window, and a full write of the schedule into a copy of the IFC.

### The idea

`xray-4d` is a Node program that runs the same steps as the 4D tab (chapters 24 to 27), one command per step. Every step
leaves a file that a person can open and correct, and every step is deterministic: the same inputs give the same files.
That is what makes a weekly run safe.

```
schedule.xer + model.ifc --link--> links.json (+ link-report.html, + model.4d.ifc)
links.json --plan--> build.4d.json --script--> film.xrayanim (editable)
                                   --render--> build.mp4
                                   --pack----> build.html (kiosk page, autoplay)
xray-4d all ... -o out/   every step in one run, stopping at the first failure
```

Run it from the `web/` folder of the repository (Node 22 needed):

```
node tools/xray-4d.mjs inspect schedule.xer
npm run 4d -- inspect schedule.xer --json
```

Every command has `--help`.

## 32.2 The commands

| Command | Does | Main output |
| --- | --- | --- |
| `inspect` | reads an XER and reports on it | a text report, or JSON with `--json` |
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

A file with several projects needs `--project NAME`; without it, the error lists them.

### inspect

`inspect schedule.xer [--project NAME] [--depth N] [--json]`. The reader looks fields up by name, so a different P6 version
with other column order still reads. It takes UTF-8, or Windows-1252 as P6 writes it. Data problems become warnings; only
a file that is not an XER, or a project choice that cannot be made, stops the tool.

### link

```
xray-4d link model.ifc schedule.xer --config map.4d.json [--assignments a.json] [--prior links.json]
             [--id-property P] [--min-coverage 0.9] [--project NAME] [--write-ifc out.ifc] [--report r.html] -o links.json
```

It uses the six tiers of chapter 26. Two files feed it besides the model and schedule:

- `--config` is the configuration (chapter 28). JSON only; a `.yaml` file is refused with exit 3.
- `--assignments` is the mapping tool's export. `--prior` keeps the accepted links of an earlier `links.json`.

The coverage (share of elements linked) is printed to stderr. Below `--min-coverage`, the files are still written and the
exit code is 4. That makes the exit code a gate for a pipeline without hiding the output.

### plan

```
xray-4d plan model.ifc schedule.xer links.json --config map.4d.json [--view planned|actual|variance] [--baseline b.xer]
             [--window all|lookahead:6w|range:2027-05-01..2027-07-01] [--length 120s | --pace 1w=2s] [--write-ifc out.ifc]
             -o build.4d.json
```

More flags: `--explode auto|floor|off` (`floor` is each floor apart), `--fade S` (fade-in seconds), `--issues` (keep issue pins and drawings in
the film), `--zone-camera "Erdgeschoss=EG south"` (repeatable: a saved view for a storey; `--views views.json`, an export of the Views tab, checks
the names), `--legend on|off`, `--strip on|off` and `--no-temporary-works` (leave out the rules of chapter 27A). `xray-4d all` takes
`--no-temporary-works` too.

The style comes from the configuration; flags override it. `--length` fits the film to a length. `--pace 1w=2s` fixes the
speed (one schedule week per 2 s). Give one of them, not both. `lookahead:6w` starts at the data date. A baseline `.xer` is
matched by activity code and gives the planned side of the variance view.

### script

```
xray-4d script build.4d.json --model model.ifc [--style calm|dynamic] [--labels N] [--no-explode] [--no-section]
               [--explode auto|floor|off] [--fade S] [--name NAME] -o film.xrayanim [--notes notes.txt]
```

This is the director of chapter 27. The plan carries no geometry, so it needs `--model`: the IFC itself, or the sidecar
JSON. The notes file has one line per decision: time, date, and what and why. The script is compiled once before it is
written, as a check.

### render and pack

```
xray-4d render model.ifc build.4d.json [--script film.xrayanim] [--size 1920x1080] [--fps 30] [--format mp4|webm|png] [--hud on|off] [--legend on|off] [--strip on|off] -o build.mp4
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

`--legend` and `--strip` switch the colour legend and the schedule strip of the film for this render. Both are on unless the plan says off.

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
xray-4d all model.ifc schedule.xer --config map.4d.json -o out/ [--no-render] [--min-coverage 0.9] [--write-ifc]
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

### Which issues, and which part of the plan

| Parameter | Keeps | Example |
|---|---|---|
| `where` | the issues that pass an issue query (chapter 8, 15): `Type`, `Status`, `Priority`, `Level`, `unit`, `Set.Prop` | `where="Priority = 'High' AND Field.Area = 'North'"` |
| `near`, `radius` | the issues within `radius` metres, in plan, of an issue (`#12`, `ABC-123`), an element (tag, name, GlobalId) or a point `x,y,z` | `near=P-101A radius=15` |
| `sameLevel` | with `near`: only the level of the reference | `near=#12 radius=20 sameLevel=true` |
| `region` | the part of the plan: `model`, `level:<storey>`, `cell:<scheme>/<key>`, `bbox:x0,y0,x1,y1` (IFC metres) | `region=bbox:0,0,40,25` |
| `splitBy` | one file per value of `level`, `unit`, `part`, `type`, `priority`, `status` or a property such as `Field.Area` | `splitBy=priority` |
| `title`, `fileName` | the title of the page; a name template `{model} {region} {group} {look} {job} {n}` | `fileName="{model}-{group}-open"` |

`where` and `near` combine (both must hold), on top of the region. With `near` the plan shows the square around the point. A property that a
template marks private (a person) is refused as a `splitBy` and its name is left out of the title block. The files hold no person names and no keys.

More recipes:

```
# the open items within 15 m of a tag, on its own level, as one HTML (add --param gps=true for a model with a location: the walking page)
node tools/xray.mjs run issues.overhead --param format=html --param near=P-101A --param radius=15 \
     --param sameLevel=true --param "where=Status = 'Open'" --issues punch.json --out p101a.html models/Process-Plant.ifc

# an area cut from the plan (x0,y0,x1,y1), as SVG, with a title
node tools/xray.mjs run issues.overhead --param region=bbox:0,0,40,25 --param title="Pump bay" --issues punch.bcfzip --out bay.svg models/Process-Plant.ifc

# one HTML per contractor-area value
node tools/xray.mjs run issues.overhead --param format=html --param splitBy=Field.Area --issues punch.json --out areas/ models/Process-Plant.ifc
```

### Many files from one load: a job file

When a weekly pack has many parts, write them down once. A job file is a JSON list of jobs, or `{ "defaults": {...}, "jobs": [...] }` where each job takes
the defaults it does not set. A job has the parameters above plus `name`, `look`, `format`, `gps`, `props` and `cut`:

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

### Limits and gotchas

- There is no renderer on the command line: the **3D picture of the area and the pictures per issue** (chapter 15) are made in the viewer only.
  The files have the plan and the table. (A headless browser could drive the viewer for them; `xray` does not do that yet.)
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
