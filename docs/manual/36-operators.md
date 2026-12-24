# 36. Command line and operators [D]

## 36.1 One command, many doors

You want the same answer at your desk, in a nightly job and from an agent: how many elements are on each storey, which
ones are doors, how far apart are these two pumps. Typing the question into the viewer works once. A script that opens
a browser every night does not.

### The idea

Every command the viewer knows as a button, a key or a palette entry can be an **operator**: a named command with typed
parameters, a safety class and a result. The viewer, the command palette, the `xray` command line, the agent bridge and
animation scripts all call the same registry, so a command works the same way wherever you reach it.

Each operator says what it can do at worst. **read** changes nothing. **view** changes what you see (camera, hides,
selection, display mode). **write** changes stored project data (sets, saved views, issues, partitions). **export**
sends data out of the viewer (a download, a file). **destructive** removes data that undo cannot bring back, so the
command line wants `--yes`.

An operator also says what it needs. Most data operators need only a model, so `xray` runs them with no browser:
it reads the IFC files you name, with no meshes. Operators that need the camera or the geometry (the section box,
exploded view, the penetration check) are refused with a plain reason and exit code 2.

## 36.2 Try it: ask FZK-Haus and the process plant from a terminal

Open a terminal in the `web` folder of the repository.

1. List what exists: `node tools/xray.mjs ops list`. The third column says whether the operator runs without the viewer.
2. Count by storey, with the volume of the bounding boxes:
   `node tools/xray.mjs run quantities.table models/AC20-FZK-Haus.ifc --param by=storey --param sum=bounds.volume --json`
   You see two rows, Dachgeschoss and Erdgeschoss, with 56 and 26 elements.
3. Write the same table for the process plant as a spreadsheet:
   `node tools/xray.mjs run quantities.export models/Process-Plant.ifc --param by=class --out out/`
   `out/quantities.csv` appears. A command that exports writes only under `--out`.
4. Ask which parts of the plant sit where: `node tools/xray.mjs run model.summary models/Process-Plant.ifc --json`
   lists the storeys, units and systems with the number of elements in each cell.
5. Classify by rules, with no decision model and no network:
   `node tools/xray.mjs run classify.run models/Process-Plant.ifc --json` counts the disciplines (piping, structure,
   electrical and so on). `classify.export` writes the results as `classification.csv`.
6. Measure between two elements by GlobalId:
   `node tools/xray.mjs run measure.distance models/AC20-FZK-Haus.ifc --param a=<id> --param b=<id> --json`
   gives the gap between their bounding boxes and the distance of the centres.
7. Save a criteria set for import in the Sets panel:
   `node tools/xray.mjs run sets.export models/AC20-FZK-Haus.ifc --param name=Doors --param "criteria=class = 'IfcDoor'" --param model=fzk-haus --out out/`

8. Compare a model with an earlier revision of it. Copy `models/AC20-FZK-Haus.ifc` to `earlier.ifc`, open the copy in a
   text editor, find the first `IFCWALLSTANDARDCASE(` line and add a word to the wall's name (the third value), then run:
   `node tools/xray.mjs run revision.compare models/AC20-FZK-Haus.ifc --param earlier=earlier.ifc --json`
   The result says `0 new, 0 deleted, 1 changed, 81 unchanged`, and the one entry is the wall, flagged `attributes`.
   With the unedited copy all 82 are unchanged. For a report you can open in a spreadsheet, run
   `node tools/xray.mjs run revision.report models/AC20-FZK-Haus.ifc --param earlier=earlier.ifc --out out/`:
   `out/` gets `revision-earlier-to-AC20-FZK-Haus.csv` (one row per change) and a `-summary.md`.
   `node tools/xray.mjs run config.save --out out/` writes the default settings as `xray-config.xray.yaml`.

9. Read a BCF file from the command line, with no viewer and no model: `node tools/xray.mjs run bcf.open --param file=issues.bcfzip --json`.
   Any `.bcf` or `.bcfzip` will do, for instance one saved with the BCF export of the viewer. The result gives the BCF version and
   the counts of topics, comments, viewpoints and warnings, for example `BCF 2.1: 3 issues, 4 viewpoints`. Nothing is written. With
   `--issues other.bcfzip` the topics are added to that list for the run (`--param merge=true` keeps the ones already there).
10. Ask the plant which parts touch the pumps:
   `node tools/xray.mjs run plant.connected models/Process-Plant.ifc --param "of=class = 'IfcPump'" --json`
   lists the pipe fittings and pipes next to the 11 pumps, and says the connections were worked out from ends that touch.

`--select "<criteria>"` starts the run with a selection, for operators that act on it. `--json` prints the result to
standard output; messages go to standard error. Exit codes: 0 done, 1 bad input, 2 refused, 3 failed.

## 36.3 How it works

The registry checks the parameters against the operator's schema, then its needs, then its own check (the sentence you
see greyed in the palette), then the safety class for the way you came (a key press, the palette, a script, the agent,
the command line). Only then does it load the operator's code, so listing 50 operators costs nothing.

Read and view operators leave no trace in the ledger. A write operator records one `op.run` event with the parameters
reduced to what is safe to keep: no names, no file paths, long text and long lists as a count and a hash. Operators
whose parameter is a name you typed mark it private, so it never reaches the ledger.

Keys keep working as before. A key press is a binding of an action to an operator; hold keys, such as the arrow keys
of walk mode, stay plain actions. A key that repeats while you hold it, such as zoom, runs its operator again for each
repeat.

## 36.4 Limits and gotchas

- Headless means no geometry. Distances use bounding boxes, not meshes. The penetration check needs triangles, so it runs
  in the viewer only.
- `revision.compare` on the command line matches elements by GlobalId and compares their class, name, type, storey, material and
  properties. It has no triangles, so it does not see a moved or reshaped element, and an element whose GlobalId changed counts
  as deleted and new. In the viewer the comparison also uses the geometry and opens the review walk.
- Operators that open a dialog in the viewer (`config.save`, `config.load`, `identity.export`, `identity.import`,
  `revision.compare`, `markup.new`) open it when you give no parameters, and do the work at once when you give them. The
  concrete export and the decisions export are viewer only: the ids come from the geometry, and the decisions are the ones made
  in your browser.
- `classify.run` on the command line uses the rules only. In the viewer it runs the panel's classifier, which may use the
  decision model you configured.
- `bcf.open` reads the file and counts what is in it; it does not check the topics against the model. In the viewer a file
  replaces the issues that are open unless you pass `merge`; the file picker (no parameter) merges when you have unsaved issues.
- `clash.list` runs the penetration analysis, which needs the geometry, so it is refused on the command line. `plant.connected`
  uses bounding boxes and runs there. `fourd.stateAt` runs there with a plan file made by `xray-4d plan`; without a file it reads
  the plan of the 4D tab. `revision.diff` is the read form of the comparison.
- Agents and scripts cannot run export or destructive operators on their own: the agent chip asks you each time, and a
  script may only use read and view operators.

## 36.5 Reference of every operator

This part is generated from the registry (`npm run docs:operators` in `web`); do not edit it by hand.

<!-- operators:begin -->

230 operators, 57 of them run without the viewer.

### 4D

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `fourd.activities` | read | no | palette, mcp, script |
| `fourd.assign` | write | no | palette, mcp |
| `fourd.baseline` | write | no | palette, mcp |
| `fourd.config.load` | write | no | palette, mcp |
| `fourd.config.save` | export | no | palette, mcp, script |
| `fourd.ganttShow` | view | no | palette, mcp, script |
| `fourd.link` | write | no | palette, mcp |
| `fourd.load` | write | no | palette, mcp |
| `fourd.pause` | view | no | palette, mcp, script |
| `fourd.play` | view | no | palette, mcp, script |
| `fourd.progressList` | read | no | palette, mcp, script |
| `fourd.progressMark` | write | no | palette, mcp |
| `fourd.seekDate` | view | no | palette, mcp, script |
| `fourd.stateAt` | read | yes | palette, cli, mcp, script |
| `fourd.stop` | view | no | palette, mcp, script |

**`fourd.activities`**: 4D: list the activities. The activities of the 4D plan with start and finish dates (ISO), percent complete, whether they are critical, and how many elements they build. The plan is built first when it is not yet.

- `filter` (string, optional): Only activities whose id or name contains this text (not case-sensitive).
- `onlyCritical` (boolean, default `false`): Only critical activities.
- `onlyLinked` (boolean, default `false`): Only activities that have elements.
- `limit` (integer, 1..5000, default `500`): How many to return.

Needs: viewer, model.

**`fourd.assign`**: 4D: assign elements to an activity. Ties elements (GlobalIds) to one activity by hand as an accepted link that later link runs keep. The schedule must be linked first (fourd.link).

- `activity` (string, required): The activity id (task code) in the schedule.
- `elements` (array, optional): The elements to link. The selection when absent.
- `role` (string, `build` / `remove`, default `"build"`): build: the activity puts the elements up. remove: it takes them out.
- `replace` (boolean, default `false`): Drop the earlier hand-made links of this activity and role first.

Needs: viewer, model.

**`fourd.baseline`**: 4D: set or clear the baseline. Reads a second schedule as the baseline (matched by activity id) that the variance view and the Gantt compare against, or clears it.

- `file` (object, a file, optional): The baseline schedule file. In the viewer the file picker opens when it is absent.
- `clear` (boolean, default `false`): Remove the baseline. No file is read.
- `project` (string, optional): The project (short name) to take when the file holds several.

Needs: viewer, model.

**`fourd.config.load`**: 4D: load a configuration. Reads a .4d.json file and replaces the 4D configuration with it. Problems in the file are listed and the fields concerned are left out.

- `file` (object, a file, optional): The .4d.json file. In the viewer the file picker opens when it is absent.

Needs: viewer, model.

**`fourd.config.save`**: 4D: save the configuration. Hands out the 4D configuration (rules, styles, split rules, activities marked not in the model) as a .4d.json file.

- `name` (string, default `"config"`): The file name without the extension.

Needs: viewer, model.

**`fourd.ganttShow`**: 4D: Gantt chart. Opens, folds or closes the Gantt chart along the bottom of the 3D view (it needs a 4D plan, see the 4D tab), and can zoom its time scale. State: open (expanded), collapse (header only), toggle (fold or expand) or close.

- `state` (string, `open` / `collapse` / `toggle` / `close`, default `"open"`): open the chart expanded, fold it to its header, toggle, or close it.
- `zoom` (string, `fit` / `weeks` / `months`, optional): Also zoom the time scale: fit the whole job, weeks or months.

Needs: viewer, model.

**`fourd.link`**: 4D: link the schedule to the model. Runs the linker: native tasks, an id property, the configuration and the location, trade and zone assignments tie activities to elements, and activities left over get proposals that stay proposed until they are decided. Hand-made assignments are kept.

- No parameters.

Needs: viewer, model.

**`fourd.load`**: 4D: open a schedule. Reads a schedule file (Primavera P6 .xer, Microsoft Project XML, a CSV table or an IFC with a work schedule; the format is found from the content) as the schedule of the 4D tab, or takes the work schedule inside the model. Link it next with fourd.link.

- `file` (object, a file, optional): The schedule file. In the viewer the file picker opens when it is absent.
- `fromModel` (boolean, default `false`): Use the work schedule inside the model IFC instead of a file.
- `project` (string, optional): The project (short name) to take when the file holds several.

Needs: viewer, model.

**`fourd.pause`**: 4D: pause the film. Pauses the playing 4D film where it is. fourd.play carries on.

- No parameters.

Needs: viewer.

**`fourd.play`**: 4D: play the film. Plays the 4D film from the start or from a date, or carries on a paused one. The schedule has to be linked first.

- `from` (string, optional): Start at this schedule date (2026-03-15). The start of the plan when absent.

Needs: viewer, model.

**`fourd.progressList`**: 4D: site progress records. The site progress records of this model and schedule (what people marked Started, Installed or N % on site), what they change in the plan and the conflicts with the schedule.

- `limit` (integer, 1..2000, default `200`): The most records listed.

Needs: viewer, model.

**`fourd.progressMark`**: 4D: mark site progress. Records site progress on an activity (activity: its code, such as A310) or on the elements selected in 3D: started, installed or a percent complete, on a date (today when absent) with a note. The plan, the film and the S-curve then show it over the P6 schedule (Apply site progress). Needs a schedule in the 4D tab.

- `state` (string, `started` / `installed` / `percent` / `not-started`, required): started, installed, percent (with percent) or not-started.
- `percent` (number, 0..100, optional): With state percent: how far the work is, 0 to 100.
- `activity` (string, optional): The activity code. The elements selected in 3D when absent.
- `date` (string, optional): The day the work stood so, 2027-03-01. Today when absent.
- `note` (string, optional): A short note kept with the record.

Needs: viewer, model.

**`fourd.seekDate`**: 4D: go to a date. Shows the model as built on a date of the schedule (needs a linked schedule, see the 4D tab).

- `date` (string, required): A date such as 2026-03-15 (ISO).

Needs: viewer, model.

**`fourd.stateAt`**: 4D: state of the elements on a date. The state of the elements of a 4D plan on a date: future, existing, active, complete, behind, ahead or removed, as counts and, with state, the elements in that state (the script sets `late at date`, `completed at date` and the others). The plan is a plan file made by `xray-4d plan`, so it runs on the command line; without a file it is the plan the 4D tab built.

- `date` (string, required): The date, year-month-day such as 2027-03-01.
- `plan` (object, a file, optional): A 4D plan file (.4d.json). The plan of the 4D tab when absent.
- `planName` (string, optional): Which loaded plan, when several are (the name of the schedule).
- `state` (string, `existing` / `future` / `active` / `complete` / `removed` / `behind` / `ahead`, optional): Also list the elements in this state.
- `limit` (integer, 1..5000, default `500`): The most elements listed.

Needs: model.

**`fourd.stop`**: 4D: stop the film. Stops the 4D film and puts the view back as it was.

- No parameters.

Needs: viewer.

### BCF

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `bcf.clear` | view | no | palette, cli, mcp, script |
| `bcf.create` | write | no | palette, mcp |
| `bcf.export` | export | yes | palette, cli, mcp, script |
| `bcf.open` | write | yes | palette, cli, mcp |
| `issues.import` | write | yes | palette, cli |
| `issues.importSchema` | read | yes | palette, cli, mcp, script |
| `issues.loadSample` | write | no | palette, mcp |
| `issues.summary` | read | yes | palette, cli, mcp, script |
| `issues.validateImport` | read | yes | palette, cli, mcp, script |

**`bcf.clear`**: BCF: clear viewpoint. Undoes what the applied viewpoint changed: hides, colours and clip planes.

- No parameters.

Needs: viewer, issues.

**`bcf.create`**: Issues: new issue from the current view. Opens the new issue dialog; with a title it makes the issue from the current view at once.

- `title` (string, optional): Title of the issue; the dialog opens when empty.

Needs: viewer, model, issues.

**`bcf.export`**: BCF: export. Writes the issues as a BCF file (a download in the viewer, a file under --out on the command line).

- `version` (string, `2.1` / `3.0`, optional): BCF version; the one set in the BCF settings when empty (headless: 2.1).

Needs: issues.

**`bcf.open`**: BCF: open file. Opens a BCF file (.bcf, .bcfzip, version 2.1 or 3.0). In the viewer, without a file, the Issues drawer opens with the file picker; with a file the topics replace the loaded ones, or join them with merge. On the command line it reads the topics, comments and viewpoints of the file and reports the counts; when issues are given with --issues the topics are added to that list for the run (nothing is written).

- `file` (object, a file, optional): The BCF file, .bcf or .bcfzip. The file picker opens when absent (viewer only). On the command line: --param file=path/to/issues.bcfzip.
- `merge` (boolean, default `false`): Keep the issues that are open and add the file to them; false replaces the list (a topic with the same id is replaced either way).

Needs nothing but itself.

**`issues.import`**: Issues: import a CSV or JSON list. Import a punch or RFI list, anchored by tag or coordinates, with the location from the partitions. On the command line it writes the issues as BCF under --out; the console summary goes to standard error.

- `file` (object, a file, optional): The list, .csv or .json. In the viewer the file picker opens when it is absent.
- `source` (string, optional): Names the list for dedupe; the file name without date or version when absent.
- `tagProp` (string, default `"auto"`): The element property that holds the tags: "auto" (only when one property is clearly the tag property), "none", or a property key; several separated by comma.
- `mapping` (object, optional): Column name to target: title, description, type, status, priority, dueDate, labels, level, tag, globalId, x, y, z, externalId, ignore, or Set.Prop. Detected when absent.
- `unit` (string, `m` / `mm` / `ft`, default `"m"`): Unit of x, y, z.
- `frame` (string, `ifc` / `viewer`, default `"ifc"`): Frame of x, y, z.
- `defaultType` (string, default `"Punch"`): Topic type of rows without one.
- `updateStatus` (boolean, default `false`): Let the file overwrite the status of an issue that exists already.
- `dryRun` (boolean, default `false`): Plan only: report the counts and change nothing.

Needs: model.

**`issues.importSchema`**: Issues: import format and schema. The published format of the issue import, xray-issue-import/1 (version 2 with --param version=2, typed properties and links): the JSON Schema (json-schema), a CSV template with the canonical columns (csv-template) or the field reference (markdown). The text is in the result and, with write on, also written: on the command line to --out, in the viewer as a download.

- `format` (string, `json-schema` / `csv-template` / `markdown`, default `"json-schema"`): Which text.
- `version` (integer, `1` / `2`, default `1`): The version of the format: 1 (xray-issue-import/1) or 2 (typed properties and links).
- `write` (boolean, default `true`): Write the text as a file (--out on the command line). Off: only the result holds it.

Needs nothing but itself.

**`issues.loadSample`**: Issues: load the sample issues of this model. Add the sample issue set that ships for the open sample model (the process plant or the FZK-Haus) as issues with pins, so a script or a walkthrough has something to visit. Importing it again updates the same issues. A model without a sample set answers with an error.

- `name` (string, optional): The id of a sample list (process-plant-punch, process-plant-punch-json, fzk-haus-punch). The set of the open model when absent.

Needs: model, viewer.

**`issues.summary`**: Issues: summary. The issues of the open BCF (or --issues file) counted by status, type and priority.

- No parameters.

Needs: issues.

**`issues.validateImport`**: Issues: check an import file. Check an issue import file (.json or .csv, format 1 or 2) without a model and without importing. Lists each problem with its JSON pointer or its row and column, and fails when the file would be refused or an issue would be left out. This is the converter test. Values of the file are never printed.

- `file` (object, a file, required): The list, .csv or .json.
- `keepPeople` (boolean, default `false`): Check as if "Keep people's names" were ticked (person values are then read, not skipped).

Needs nothing but itself.

### Clashes

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `clash.list` | read | no | palette, mcp, script |

**`clash.list`**: Clashes: list the rows. The clash rows of the model, worst first: the penetrations (and, when asked, what the Clearance tool found) with title, severity, priority, status, gap, storey, the two GlobalIds and where they meet. The rows of `repeat for each clash in clashes` of the script language. It runs the Penetrations analysis, which needs the geometry of the model, so it is refused on the command line.

- `checks` (array, optional): The checks to list; penetration when absent. Clearance reads what the Clearance tool found.
- `priority` (string, `High` / `Normal` / `Low`, optional): Only rows of this priority.
- `status` (string, `opening` / `no opening` / `unknown`, optional): Only penetrations with this status.
- `limit` (integer, 1..2000, default `200`): The most rows returned; the count says how many there are.

Needs: viewer, model, geometry.

### Cleanup

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `cleanup.hide` | view | no | palette, mcp, script |
| `cleanup.preview` | view | no | palette, mcp, script |
| `cleanup.restore` | view | no | palette, mcp, script |

**`cleanup.hide`**: Cleanup: hide matches. Hides the elements that match the cleanup rules. "Cleanup: restore hidden" brings them back. The cleanup records its own ledger event.

- No parameters.

Needs: viewer, model.

**`cleanup.preview`**: Cleanup: preview matches. Tints the elements that match the cleanup rules and frames them, without hiding anything.

- No parameters.

Needs: viewer, model.

**`cleanup.restore`**: Cleanup: restore hidden. Shows again the elements that cleanup hid (the ones you hid by hand stay hidden).

- No parameters.

Needs: viewer, model.

### Data

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `export.glb` | export | no | palette, mcp, script |
| `ifc.save` | export | no | palette, mcp |
| `ifc.saveCleaned` | export | no | palette, mcp |
| `preset.delete` | write | no | palette, mcp |
| `preset.duplicate` | write | no | palette, mcp |
| `preset.export` | export | no | palette, mcp, script |
| `preset.import` | write | no | palette, mcp |
| `preset.rename` | write | no | palette, mcp |
| `preset.save` | write | no | palette, mcp |
| `preset.update` | write | no | palette, mcp |
| `quantities.export` | export | yes | palette, cli, mcp, script |
| `quantities.table` | read | yes | palette, cli, mcp, script |
| `sets.delete` | write | no | palette, mcp |
| `sets.duplicate` | write | no | palette, mcp |
| `sets.export` | export | yes | palette, cli, mcp, script |
| `sets.import` | write | no | palette, mcp |
| `sets.rename` | write | no | palette, mcp |
| `sets.update` | write | no | palette, mcp |

**`export.glb`**: Export the model as glb. Builds a glb of the model as it is after cleanup and simplification, with the properties unless you strip them, and downloads it.

- `stripProperties` (boolean, default `false`): Leave the properties out (a smaller file).

Needs: viewer, model, geometry.

**`ifc.save`**: IFC: save with the viewer's data. Writes a copy of the IFC file with the classification, review and 4D data added. Needs the IFC file the model was opened from.

- `scope` (string, `all` / `reviewed`, default `"all"`): All classified elements or the reviewed ones.

Needs: viewer, model.

**`ifc.saveCleaned`**: IFC: save a cleaned copy. Writes a copy of the IFC file without the elements that cleanup hid. The source file is not changed. Needs the IFC file the model was opened from.

- `withClassification` (boolean, default `true`): Write the classification of the elements that stay.

Needs: viewer, model.

**`preset.delete`**: Preset: delete. Deletes one user preset. Built-in presets cannot be deleted. The run can be undone with ops.undoLast.

- `preset` (string, required): The preset: its id, name or key number (preset.list gives them).

Needs: viewer, model.

**`preset.duplicate`**: Preset: duplicate. Copies any preset, built-in ones too, as a new user preset named "<name> copy".

- `preset` (string, required): The preset: its id, name or key number (preset.list gives them).

Needs: viewer, model.

**`preset.export`**: Presets: export a file. Writes the user presets (or all with all) as an xray-presets file that preset.import and the Presets panel read.

- `all` (boolean, default `false`): Include the built-in presets.

Needs: viewer.

**`preset.import`**: Presets: import. Adds the presets of an xray-presets file or document as user presets. Ids and names are made unique.

- `file` (object, a file, optional): The .json file from the Presets panel or preset.export. The file picker opens in the viewer when neither file nor document is given.
- `document` (object, optional): The document itself, as the export gives it, instead of a file.

Needs: viewer, model.

**`preset.rename`**: Preset: rename. Renames a user preset. A name that is taken gets a number.

- `preset` (string, required): The preset: its id, name or key number (preset.list gives them).
- `name` (string, required): The new name.

Needs: viewer, model.

**`preset.save`**: Preset: save the current look. Saves the current settings as a user preset. sections lists which groups of settings to keep; the usual ones when absent.

- `name` (string, required): The name of the preset.
- `description` (string, optional): One sentence about it.
- `sections` (array, optional): The sections of the parameters to keep, such as ["xray", "section"].

Needs: viewer, model.

**`preset.update`**: Preset: update. Changes a user preset: its name, its description, and with recapture the settings it holds (taken from the viewer now). Built-in presets cannot change.

- `preset` (string, required): The preset: its id, name or key number (preset.list gives them).
- `name` (string, optional): A new name.
- `description` (string, optional): A new description.
- `recapture` (boolean, default `false`): Take the current settings into the preset.
- `sections` (array, optional): With recapture: the sections to keep. The usual ones when absent.

Needs: viewer, model.

**`quantities.export`**: Quantities: export as CSV. The same table as quantities.table, written as quantities.csv (a download in the viewer, a file under --out on the command line).

- `by` (string, `class` / `storey` / `material` / `file` / `partition`, default `"class"`): What to group the elements by.
- `scheme` (string, optional): With by = partition: the scheme id (storey, tagPrefix, xyCluster ...); the first scheme of the location path when empty.
- `sum` (string, optional): A property to add up, such as Qto_WallBaseQuantities.NetVolume, or bounds.volume for the volume of the bounding boxes.
- `where` (string, criteria, optional): Only the elements that match this criteria text.

Needs: model.

**`quantities.table`**: Quantities: count and sum by class, storey, material, file or partition. A table of the elements by class, storey, material, file or partition cell, with the count and, when asked, the sum of a property. Returned as rows.

- `by` (string, `class` / `storey` / `material` / `file` / `partition`, default `"class"`): What to group the elements by.
- `scheme` (string, optional): With by = partition: the scheme id (storey, tagPrefix, xyCluster ...); the first scheme of the location path when empty.
- `sum` (string, optional): A property to add up, such as Qto_WallBaseQuantities.NetVolume, or bounds.volume for the volume of the bounding boxes.
- `where` (string, criteria, optional): Only the elements that match this criteria text.

Needs: model.

**`sets.delete`**: Set: delete. Deletes one set. The run can be undone with ops.undoLast.

- `set` (string, required): The set: its name (sets.list gives them).

Needs: viewer, model.

**`sets.duplicate`**: Set: duplicate. Copies a set with its members or query to the place after it, named "<name> copy".

- `set` (string, required): The set: its name (sets.list gives them).

Needs: viewer, model.

**`sets.export`**: Sets: export a criteria set. Writes a selection set made from a criteria text as an xray-sets file (sets.json), ready to import in the Sets panel.

- `name` (string, required): Name of the set.
- `criteria` (string, criteria, required): Criteria text of the query language.
- `model` (string, optional): The model name the sets file is for (the sample name, such as fzk-haus); "model" when empty.

Needs: model.

**`sets.import`**: Sets: import. Adds the sets of an xray-sets file or document. A set with the same name is replaced; criteria sets are evaluated against this model.

- `file` (object, a file, optional): The .json file from the Sets panel or sets.export. The file picker opens in the viewer when neither file nor document is given.
- `document` (object, optional): The document itself, as the export gives it, instead of a file.

Needs: viewer, model.

**`sets.rename`**: Set: rename. Renames a set. A name that is taken gets a number.

- `set` (string, required): The set: its name (sets.list gives them).
- `to` (string, required): The new name.

Needs: viewer, model.

**`sets.update`**: Set: update. Updates a set: a plain set takes the current selection as its members; a criteria set is evaluated again. With query the set becomes a criteria set with that query.

- `set` (string, required): The set: its name (sets.list gives them).
- `query` (string, criteria, optional): A new query for the set, such as ifcClass = 'IfcWall'. Without it a plain set takes the selection.

Needs: viewer, model.

### Export

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `film.picture` | export | no | script |
| `report.write` | export | no | palette, cli, mcp, script |
| `still.batch` | export | no | palette, mcp, script |
| `still.take` | export | no | palette, mcp, script |
| `view.exportBlender` | export | yes | palette, cli, mcp, script |

**`film.picture`**: Save a still of the film (picture). The still of a script: `export picture(name = "pump-room")`. In a recording (the Record button, `xray film`) it is the composed frame at that moment of the film, without the HUD (timer, progress bar, captions) unless hud is true, saved next to the video as <name>.png (or .jpg), at the size of the film or at width and height. In live play the browser downloads a PNG of the view. The name is a file name: letters, digits, spaces, - and _.

- `name` (string, default `"picture"`): File name without the extension: letters, digits, spaces, - and _.
- `hud` (boolean, default `false`): Draw the HUD (timer, progress bar, captions, labels, legend) over the picture in a recording; off by default.
- `width` (integer, px, 1..16384, optional): Width in pixels; the size of the film (the window in live play) when absent.
- `height` (integer, px, 1..16384, optional): Height in pixels; the size of the film (the window in live play) when absent.
- `scale` (number, 0.1..8, optional): Times the size of the film or the window, for a side that is not given.
- `format` (string, `png` / `jpg`, optional): The file format; png when absent. The same options as still.take.
- `background` (string, colour, optional): In live play: a colour that replaces the background of the view.
- `transparent` (boolean, optional): In live play: a png with no background behind the model.

Needs: viewer.

**`report.write`**: Write the results of the checks (CSV, JSON or BCF). Writes every result of the last run of a script that has `check` blocks: csv has one row per element and rule (rule, severity, result, reason, globalid, name, class, line), json has {checks, results}, bcf has one issue for each failure or warning with its element selected. In a script: `export report.write(name = "door-checks", format = "csv")`. No person is named in the file.

- `name` (string, default `"check-report"`): File name without the extension: letters, digits, - and _ (other characters become -).
- `format` (string, `csv` / `json` / `bcf`, default `"csv"`): csv, json or bcf (a BCF 2.1 file with one issue for each failure or warning).

Needs: model, viewer.

**`still.batch`**: Take stills of many shots. Takes a still of each shot you name, or of the shots with a tag, or of all, and saves them in one zip. Each shot keeps its own output unless you give one. The view goes back as it was afterwards.

- `shots` (array, optional): Shot names, ids or positions.
- `tags` (array, optional): Every shot that has one of these tags.
- `all` (boolean, default `false`): Every shot.
- `name` (string, default `"stills"`): The zip file name without the extension.
- `width` (integer, px, 0..16384, optional): Width in pixels. The output of the shot, else the window width times scale.
- `height` (integer, px, 0..16384, optional): Height in pixels. The output of the shot, else the window height times scale.
- `scale` (number, 0.1..8, optional): Times the window size, for a side that is not given.
- `format` (string, `png` / `jpg`, optional): The file format; png when absent.
- `background` (string, colour, optional): A colour like #ffffff that replaces the background of the view.
- `transparent` (boolean, optional): A png with no background behind the model.
- `hud` (boolean, optional): Draw the caption (the title and subtitle of the shot) over the picture.

Needs: viewer, model.

**`still.take`**: Take a still. Saves a picture of a shot, or of the view as it is now, at a size: png or jpg, with a background colour or transparent, with the caption if asked. The file is named after the shot. The screen keeps its size.

- `shot` (string, optional): The shot to take; the current view when absent. The view goes back as it was afterwards.
- `name` (string, optional): The file name without the extension; the shot name, or "still", when absent.
- `width` (integer, px, 0..16384, optional): Width in pixels. The output of the shot, else the window width times scale.
- `height` (integer, px, 0..16384, optional): Height in pixels. The output of the shot, else the window height times scale.
- `scale` (number, 0.1..8, optional): Times the window size, for a side that is not given.
- `format` (string, `png` / `jpg`, optional): The file format; png when absent.
- `background` (string, colour, optional): A colour like #ffffff that replaces the background of the view.
- `transparent` (boolean, optional): A png with no background behind the model.
- `hud` (boolean, optional): Draw the caption (the title and subtitle of the shot) over the picture.
- `title` (string, optional): A caption title for this still; the title of the shot when absent.
- `subtitle` (string, optional): A caption subtitle for this still.

Needs: viewer, model.

**`view.exportBlender`**: Export a style to Blender (Python script). Writes a self-contained Python script that sets up a Blender scene in a style of the viewer: the own colour and opacity of every element, materials, world, camera, render settings, section, edges, glow and the focus in front. Run it in Blender (blender file.blend --python style.py) or paste it in the Text Editor. In the viewer it opens a dialog; on the command line the camera is a 3/4 view of the model.

- `preset` (string, default `"current"`): Preset id, name or key number, or "current" for the view as it is now.
- `engine` (string, `eevee` / `cycles`, default `"eevee"`): The Blender render engine to set up.
- `target` (string, `bonsai` / `gltf`, default `"bonsai"`): bonsai: the IFC is open in Bonsai (IFC coordinates). gltf: the model was imported from the GLB of tools/ifc2glb.py.
- `occluders` (string, `auto` / `exported` / `recompute`, default `"auto"`): How the elements in the way of the focus are ghosted. auto: the opacities the viewer shows now (current view in the viewer), else Blender works them out. exported: the viewer's. recompute: Blender casts rays from the focus to its camera and applies the viewer's formula.
- `camera` (boolean, default `true`): Put the camera in the script.
- `section` (boolean, default `true`): Put the section box, section plane and the peel or behind cuts in the script.
- `elements` (string, `ids` / `classes`, default `"ids"`): ids: lists of GlobalIds (focus, context, hidden, tinted) as well as the classes. classes: by IFC class only.
- `tints` (boolean, default `true`): Per-element colours (with elements = ids).
- `highlight` (boolean, default `true`): Mix the viewer's selection highlight (orange, 35 %) into the selected elements, as the viewer draws them.
- `groups` (any, optional): Settings groups (JSON list or text): each has a name, a match (a rule such as `view.occluded = true`, a list of GlobalIds, a saved set or the selection) and the Blender settings its elements get (colour, opacity, desaturate, emission, roughness, metallic, wireframe, shadows, holdout, visibility, collection, pass index). The first group that matches an element takes it. Text form, one group per line: `Name: view.occluded = true -> opacity 0.2, desaturate 0.8`. Rule names have a namespace: view.focus, view.occluded, view.context, view.normal, view.hidden, view.selected, view.tinted, view.seeThrough, model.exterior, issue.anchored, ifc.class, ifc.storey, ifc.<Pset>.<Prop>, ifc.attr.<Name>; the old bare names (focus, ifcClass ...) are still read. Absent: the groups saved in the project (the built-in Focus, Occluders, Context and Hidden by default; plus See-through while that mode is on). An empty list: none.
- `groupsFile` (object, a file, optional): A .json or text file with the groups, as above (on the command line: a path). Used when groups is not given.
- `ifc` (boolean, default `false`): Save the IFC the model was opened from with the script. In the viewer: one .zip with the .py and the .ifc (same base name); on the command line: both files under --out. The script header names the IFC and says to open it in Bonsai first. Needs a model that came from IFC.
- `ifcContent` (string, `asOpened` / `withData` / `cleaned`, default `"asOpened"`): With ifc: asOpened is the file as it was opened; withData is Save IFC (the classification facets, element ids, review state and cleanup marks of the viewer added; viewer only); cleaned is Save cleaned copy (without the elements model cleanup hid; viewer only).
- `maxIds` (integer, 0..20000, default `500`): The longest GlobalId list written; longer lists are cut and the script says so.

Needs: model.

### Film

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `film.pause` | view | no | palette, mcp, script |
| `film.play` | view | no | palette, mcp, script |
| `film.record` | export | no | palette, mcp, script |
| `film.seek` | view | no | palette, mcp, script |
| `film.state` | read | no | palette, mcp, script |
| `film.stop` | view | no | palette, mcp, script |

**`film.pause`**: Film: pause. Pauses the playing film where it is.

- No parameters.

Needs: viewer.

**`film.play`**: Film: play. Carries on a paused film, or starts a fly-through or a script from the beginning (or from a time).

- `source` (string, `flythrough` / `script`, default `"flythrough"`): What to use: a fly-through (by name, the active one when absent) or a script (a saved one by name, else the text in the Script tab).
- `flythrough` (string, optional): With source flythrough: the name, id or 1-based position. The active fly-through when absent.
- `script` (string, optional): With source script: the name of a saved script. The text in the Script tab when absent.
- `scriptParams` (object, optional): Values for the param lines of the script, by name.
- `from` (number, s, 0..86400, optional): Start at this time into the film. A paused film carries on from where it is.
- `loop` (boolean, default `false`): Play again and again (a fly-through).

Needs: viewer, model.

**`film.record`**: Film: record. Records a fly-through or a script frame by frame at a fixed step and hands out the video (mp4 or webm) or a zip of png frames. The options are those of the Record dialog; with dryRun nothing is recorded and the frame count and size are returned.

- `source` (string, `flythrough` / `script`, default `"flythrough"`): What to use: a fly-through (by name, the active one when absent) or a script (a saved one by name, else the text in the Script tab).
- `flythrough` (string, optional): With source flythrough: the name, id or 1-based position. The active fly-through when absent.
- `script` (string, optional): With source script: the name of a saved script. The text in the Script tab when absent.
- `scriptParams` (object, optional): Values for the param lines of the script, by name.
- `size` (string, default `"1920x1080"`): window, or WxH in pixels such as 1920x1080 (16 to 16384 a side). The picture is made even and fitted to what the graphics card allows.
- `fps` (integer, 1..120, default `30`): Frames per second.
- `quality` (string, `low` / `medium` / `high`, default `"medium"`): The bitrate of a video.
- `format` (string, `auto` / `mp4` / `webm` / `png`, default `"auto"`): auto picks mp4 where the browser can make it, else webm. png makes a numbered frame sequence in a zip.
- `hud` (boolean, default `true`): Draw the captions, labels and progress bar into the frames.
- `name` (string, optional): The file name without the extension. The name of the fly-through or script when empty.
- `dryRun` (boolean, default `false`): Only count: return the duration, the frames, the picture size and a rough file size.

Needs: viewer, model.

**`film.seek`**: Film: go to a time. Jumps the playing film to a time, given in seconds or as a fraction of its length.

- `time` (number, s, 0..86400, optional): Seconds into the film.
- `fraction` (number, 0..1, optional): A fraction of the length, 0 to 1. Instead of time.

Needs: viewer.

**`film.state`**: Film: read the state. Whether a film is playing or paused, the time into it and its length, and whether a recording is running.

- No parameters.

Needs: viewer.

**`film.stop`**: Film: stop. Stops the film and puts the view back as it was before it started.

- No parameters.

Needs: viewer.

### Fly-through

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `flythrough.create` | write | no | palette, mcp |
| `flythrough.delete` | write | no | palette, mcp |
| `flythrough.duplicate` | write | no | palette, mcp |
| `flythrough.export` | export | no | palette, mcp, script |
| `flythrough.get` | read | no | palette, mcp, script |
| `flythrough.import` | write | no | palette, mcp |
| `flythrough.keyframe.add` | write | no | palette, mcp |
| `flythrough.keyframe.delete` | write | no | palette, mcp |
| `flythrough.keyframe.move` | write | no | palette, mcp |
| `flythrough.keyframe.update` | write | no | palette, mcp |
| `flythrough.list` | read | no | palette, mcp, script |
| `flythrough.play` | view | no | palette, mcp, script |
| `flythrough.rename` | write | no | palette, mcp |
| `flythrough.set` | write | no | palette, mcp |
| `flythrough.stop` | view | no | palette, mcp, script |

**`flythrough.create`**: Fly-through: new. Makes an empty fly-through and makes it the active one.

- `name` (string, optional): The name; the next free "Fly-through N" when absent.

Needs: viewer, model.

**`flythrough.delete`**: Fly-through: delete. Deletes one fly-through. The run can be undone with ops.undoLast.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.

Needs: viewer, model.

**`flythrough.duplicate`**: Fly-through: duplicate. Copies a fly-through with its keyframes and makes the copy the active one.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.

Needs: viewer, model.

**`flythrough.export`**: Fly-through: export a file. Writes a fly-through, or all of them, as a JSON file that flythrough.import and the Views tab read.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.
- `all` (boolean, default `false`): Write every fly-through of the model.
- `thumbnails` (boolean, default `true`): Keep the small pictures of the keyframes. Off makes a smaller file.

Needs: viewer.

**`flythrough.get`**: Fly-through: read one. One fly-through: its options, its duration and every keyframe with its timing, caption and camera.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.

Needs: viewer.

**`flythrough.import`**: Fly-through: import a file. Adds the fly-throughs of an exported file to this model. A name that is taken gets a number. The file picker opens in the viewer when no file is given.

- `file` (object, a file, optional): The .json file from flythrough.export or the Views tab.

Needs: viewer, model.

**`flythrough.keyframe.add`**: Fly-through: add a keyframe. Adds a keyframe from the current view or from a saved shot, at the end or at a position. The fields are the ones of flythrough.keyframe.update.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.
- `from` (string, `current` / `shot`, default `"current"`): current takes the view on screen; shot takes a saved shot.
- `shot` (string, optional): With from shot: the name, id or position of the shot.
- `at` (integer, 1..200, optional): The position to insert at, counted from 1. At the end when absent.
- `fields` (object, optional): Name, hold, travel, ease, fade, fade length, switch point, caption and hover card of the new keyframe.

Needs: viewer, model.

**`flythrough.keyframe.delete`**: Fly-through: delete a keyframe. Deletes one keyframe of a fly-through.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.
- `index` (integer, 1..200, required): The keyframe, counted from 1 as the timeline shows them.

Needs: viewer, model.

**`flythrough.keyframe.move`**: Fly-through: move a keyframe. Moves a keyframe to another position in the timeline.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.
- `from` (integer, 1..200, required): The keyframe, counted from 1 as the timeline shows them.
- `to` (integer, 1..200, required): The new position, counted from 1.

Needs: viewer, model.

**`flythrough.keyframe.update`**: Fly-through: update a keyframe. Changes a keyframe: its name, hold, travel time, ease, fade, switch point, caption or hover card, and with fromCurrent also the view it holds.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.
- `index` (integer, 1..200, required): The keyframe, counted from 1 as the timeline shows them.
- `fields` (object, optional): The fields to change.
- `fromCurrent` (boolean, default `false`): Replace the camera and state of the keyframe with the current view.

Needs: viewer, model.

**`flythrough.list`**: Fly-throughs: list. The fly-throughs of this model with the number of keyframes, the duration and which one is active.

- No parameters.

Needs: viewer.

**`flythrough.play`**: Fly-through: play. Plays the active fly-through, or the one with this name.

- `name` (string, optional): Name of the fly-through; the active one when empty.
- `loop` (boolean, default `false`): Play again and again.

Needs: viewer, model.

**`flythrough.rename`**: Fly-through: rename. Renames a fly-through. A name that is taken gets a number.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.
- `name` (string, required): The new name.

Needs: viewer, model.

**`flythrough.set`**: Fly-through: set options. Sets the options of a fly-through: timing by speed or by seconds per segment, the speed, look at the selection, loop and keep pins and drawings on screen.

- `flythrough` (string, optional): The fly-through: its name, its id or its 1-based position in the list. The active one when absent.
- `options` (object, required): The options to change; the others stay.

Needs: viewer, model.

**`flythrough.stop`**: Fly-through: stop. Stops the fly-through that is playing.

- No parameters.

Needs: viewer.

### Issues

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `dispatch.check` | read | yes | palette, cli, script |
| `dispatch.export` | export | yes | palette, cli, mcp, script |
| `dispatch.pages` | export | yes | palette, cli, script |
| `dispatch.solve` | export | yes | palette, cli, script |
| `issue.bulkUpdate` | write | yes | palette, cli, mcp |
| `issue.comment` | write | yes | palette, cli, mcp |
| `issue.delete` | destructive | yes | palette, cli, mcp |
| `issue.get` | read | yes | palette, cli, mcp, script |
| `issue.list` | read | yes | palette, cli, mcp, script |
| `issue.setPin` | write | no | palette, mcp |
| `issue.setViewpoint` | write | no | palette, mcp |
| `issue.update` | write | yes | palette, cli, mcp |
| `issues.createOn` | write | yes | palette, cli, mcp |
| `issues.exportField` | export | yes | palette, cli, mcp, script |
| `issues.filter` | view | no | palette, script, mcp |
| `issues.importUpdates` | export | yes | cli, mcp |
| `issues.overhead` | export | yes | palette, cli, mcp, script |
| `issues.overheadBatch` | export | yes | palette, cli, mcp, script |
| `issues.photoAdd` | write | yes | palette, cli, mcp |
| `issues.photoList` | read | yes | palette, cli, mcp, script |
| `issues.photoRemove` | write | yes | palette, cli, mcp |
| `issues.pinsColour` | view | no | palette, script, mcp |
| `issues.pinsHide` | view | no | palette, script, mcp |
| `issues.pinsOnly` | view | no | palette, script, mcp |
| `issues.pinsReset` | view | no | palette, script, mcp |
| `issues.pinsShow` | view | no | palette, script, mcp |
| `issues.related` | read | yes | palette, cli, mcp, script |
| `issues.report` | export | no | palette, mcp, script |
| `issues.select` | view | yes | palette, cli, mcp, script |
| `issues.selection` | read | yes | palette, cli, mcp, script |
| `issues.split` | view | no | palette, script, mcp |

**`dispatch.check`**: Dispatch: check a solution. Whether the plans of a solution keep every rule of the problem, with the goals worked out again. The last line is the nominal way of working to hold them against: a few issues at a time, with a trip to the site office between them. Fails when no plan is allowed.

- `problem` (object, a file, required): The problem file (xray-dispatch-problem/1) that dispatch.export wrote.
- `solution` (object, a file, required): The solution file (xray-dispatch-solution/1). It is not trusted: every rule and every number is worked out again.
- `atATime` (integer, 1..20, default `2`): Nominal: how many issues are handed out at a time, at most.
- `trip` (number, 0..480, default `30`): Nominal: minutes to come back to the site office and be out again.

Needs nothing but itself.

**`dispatch.export`**: Dispatch: export the problem. The dispatch problem of the issues, for a solver: who may do which job, where, how long, and what counts. config holds the settings (xray-dispatch-config/1), such as the dialog saves; without it each kind of issue goes to its usual team, one person each, 4 hours. The file has issue keys, titles, places, kinds and priorities; no descriptions, comments, assignees or names.

- `config` (object, a file, optional): The settings: a JSON file, xray-dispatch-config/1.
- `updates` (array, optional): What the crews reported: the files of Save updates, of xray responses apply, or the .bcfzip a GPS page sends. Done leaves the plan, not done stays in it, constrained and questions wait. The issues themselves are not changed.
- `goOn` (array, optional): Issues that waited and can go on now: pin number (12 or #12), external id or guid.
- `where` (string, optional): Only the issues that pass this query. Added to the issues filter of the settings.
- `filter` (boolean, default `true`): Viewer: only the issues the list shows. False: every issue.
- `fileName` (string, optional): The file name (default the model name and dispatch-problem.json).

Needs: model.

**`dispatch.pages`**: Dispatch: make the pages of a plan. One issue page for each walk of a plan, in the order of the plan, with an index. A long walk becomes several lists. The issues are compared with today's: closed ones are left off. Times are not on the pages.

- `problem` (object, a file, required): The problem file (xray-dispatch-problem/1) that dispatch.export wrote.
- `solution` (object, a file, required): The solution file (xray-dispatch-solution/1). It is not trusted: every rule and every number is worked out again.
- `plan` (string, optional): The id of the plan, such as plan-2. Default: the recommended one, else the first that is allowed.
- `listSize` (integer, 1..200, default `10`): Jobs on one page, about.
- `gps` (boolean, optional): The live map with You are here. Default: when the model has a location.
- `photos` (boolean, default `false`): Embed the photos of the issues.
- `look` (string, optional): How the plan is drawn (default cutaway). See issues.overhead.
- `filter` (boolean, default `false`): Viewer: keep only the issues the list shows.
- `zipName` (string, optional): Viewer: the name of the zip.

Needs: model.

**`dispatch.solve`**: Dispatch: quick plan. A plan from the small planner that is built in: good, not the best there is. An outside solver takes the same file; on the command line xray dispatch solve --solver runs one.

- `problem` (object, a file, required): The problem file (xray-dispatch-problem/1) that dispatch.export wrote.
- `effort` (number, 1..100, default `10`): How hard to try: 1 is a second or so, 100 a few minutes for a large problem.
- `fileName` (string, optional): The file name (default dispatch-solution.json).

Needs nothing but itself.

**`issue.bulkUpdate`**: Issue: update many. Sets the same fields on every issue that matches a query, or on a list of ids. Up to 2000 issues in one run. Every value is checked before any issue changes.

- `where` (string, criteria, optional): An issue query such as status = 'Open' and priority = 'High'. issues.filter lists the columns.
- `ids` (array, optional): Issue ids or #numbers. Instead of where.
- `fields` (object, required): The fields to set, by name: title (The title, 1 to 500 characters); status (The status, such as Open, In progress or Closed. The project lists its own); priority (The priority, such as High. An empty value clears it); type (The topic type, such as Issue, RFI or Punch); assignee (Who it is assigned to. A person: it is left out of results unless people is true); dueDate (The due date, 2026-03-15 or a full ISO time. An empty value clears it); description (The description text. An empty value clears it); labels (The labels, a list or a comma separated text. An empty list clears them); stage (The stage of the work, as the project names it. An empty value clears it); level (The level (storey) name of the issue. An empty value clears it). Custom properties go as Set.Prop, such as Field.Specialty, and are checked against the templates. null or an empty value clears a field that may be empty.

Needs: issues.

**`issue.comment`**: Issue: add a comment. Adds a comment to an issue. In the viewer it carries the name set in the BCF settings, and with viewpoint it also keeps the current view.

- `id` (string, optional): The issue: its id (guid, or the first characters when they are unique) or its pin number such as #7.
- `number` (integer, 1.., optional): The pin number of the issue (#7 in the list). Instead of id.
- `text` (string, required): The comment text.
- `viewpoint` (boolean, default `false`): Keep the current view with the comment (viewer only).

Needs: issues.

**`issue.delete`**: Issue: delete. Deletes an issue with its comments, viewpoints, pin and photo records. This cannot be undone.

- `id` (string, optional): The issue: its id (guid, or the first characters when they are unique) or its pin number such as #7.
- `number` (integer, 1.., optional): The pin number of the issue (#7 in the list). Instead of id.

Needs: issues.

**`issue.get`**: Issue: read one. Every field of one issue: title, status, type, priority, dates, labels, level, custom properties, the comments, viewpoints and photos (their data, not the pictures), and the pin. People are left out unless people is true.

- `id` (string, optional): The issue: its id (guid, or the first characters when they are unique) or its pin number such as #7.
- `number` (integer, 1.., optional): The pin number of the issue (#7 in the list). Instead of id.
- `people` (boolean, default `false`): Include the names of people: assignee, authors and person properties. Left out when false.

Needs: issues.

**`issue.list`**: Issue: list. The issues that match a query, with the fields you name (number, id, title, status, type, priority, dueDate, stage, labels, level, comments and Set.Prop properties). People are left out unless people is true.

- `where` (string, criteria, optional): An issue query such as status = 'Open' and priority = 'High'. issues.filter lists the columns.
- `fields` (array, optional): The columns to return, such as ["number", "title", "status"]. number, id, title, status, type and priority when absent.
- `people` (boolean, default `false`): Include the names of people: assignee, authors and person properties. Left out when false.
- `limit` (integer, 1..2000, default `200`): The most rows to return.
- `offset` (integer, 0.., default `0`): Rows to skip, for the next page.

Needs: issues.

**`issue.setPin`**: Issue: set the pin. Places the pin of an issue at a point in the viewer frame (Y up, metres) or on an element, or removes it.

- `id` (string, optional): The issue: its id (guid, or the first characters when they are unique) or its pin number such as #7.
- `number` (integer, 1.., optional): The pin number of the issue (#7 in the list). Instead of id.
- `position` (array, optional): The point as [x, y, z] in the viewer frame, metres, Y up.
- `element` (string, globalId, optional): Pin the centre of this element (its GlobalId).
- `clear` (boolean, default `false`): Remove the pin.

Needs: issues, viewer, model.

**`issue.setViewpoint`**: Issue: set the viewpoint. Takes the current view, or a saved shot, as a viewpoint of the issue: it replaces the first viewpoint, or adds one when there is none or when mode is add. A shot moves the camera to it first.

- `id` (string, optional): The issue: its id (guid, or the first characters when they are unique) or its pin number such as #7.
- `number` (integer, 1.., optional): The pin number of the issue (#7 in the list). Instead of id.
- `from` (string, `current` / `shot`, default `"current"`): current takes the view on screen; shot takes a saved shot.
- `shot` (string, optional): With from shot: the name, id or position of the shot.
- `mode` (string, `replace` / `add`, optional): replace changes the first viewpoint; add keeps it and adds one. replace when the issue has a viewpoint, else add.

Needs: issues, viewer, model.

**`issue.update`**: Issue: update fields. Changes fields of one issue: title, status, priority, type, assignee, due date, description, labels, stage, level and custom properties. Every value is checked first; one bad value changes nothing.

- `id` (string, optional): The issue: its id (guid, or the first characters when they are unique) or its pin number such as #7.
- `number` (integer, 1.., optional): The pin number of the issue (#7 in the list). Instead of id.
- `fields` (object, required): The fields to set, by name: title (The title, 1 to 500 characters); status (The status, such as Open, In progress or Closed. The project lists its own); priority (The priority, such as High. An empty value clears it); type (The topic type, such as Issue, RFI or Punch); assignee (Who it is assigned to. A person: it is left out of results unless people is true); dueDate (The due date, 2026-03-15 or a full ISO time. An empty value clears it); description (The description text. An empty value clears it); labels (The labels, a list or a comma separated text. An empty list clears them); stage (The stage of the work, as the project names it. An empty value clears it); level (The level (storey) name of the issue. An empty value clears it). Custom properties go as Set.Prop, such as Field.Specialty, and are checked against the templates. null or an empty value clears a field that may be empty.

Needs: issues.

**`issues.createOn`**: Issues: create on elements. Create one issue on each element given by GlobalId, anchored at the element (pin at its centre, level and location from the element). The title is a template: {type}: {tag} when absent. On the command line it adds the issues to --issues (or starts a new list) and writes the BCF under --out. In the viewer the selection is taken when the palette asks.

- `globalIds` (array, required): The elements, by GlobalId (up to 2000). On the command line a comma separated list.
- `type` (string, required): The issue type: RFI, Punch, Inspection, Work order or a type of the project.
- `title` (string, optional): Title, or a template with {type}, {tag}, {name}, {class}, {level}. Default {type}: {tag}.

Needs: model.

**`issues.exportField`**: Issues: export for the field. One step to what a person on site needs: an interactive HTML page (plan and 3D pictures drawn by the viewer, GPS "You are here", compass, heading-up, Nearby, photos) and/or PDF sheets, for the selected issues, the ones the list shows, the open ones, or those near an issue. It runs issues.overhead, issues.overheadBatch and issues.report underneath. In a script: export field "Level 2 walk" as html with gps, compass, nearby, 3d.

- `name` (string, optional): The title of the pages and the start of the file names.
- `which` (string, `selection` / `filter` / `open` / `all`, optional): Which issues: the selection (default when there is one), what the list shows, the open ones, or all. ids, near and where replace it.
- `ids` (array, optional): Issues by pin number (12 or #12), external id or guid.
- `near` (string, optional): Issues within radius metres of this (an issue such as #12, or a point).
- `radius` (number, 0.., optional): Metres, with near (default 10).
- `sameLevel` (boolean, default `false`): With near: only the level of the reference.
- `where` (string, optional): A query on the issues.
- `format` (string, `html` / `pdf` / `both`, default `"html"`): html: one offline page. pdf: sheets. both: one zip with the two.
- `panes` (string, `both` / `plan` / `3d`, default `"both"`): html: the panes the page starts with.
- `panel` (string, `open` / `closed` / `none`, default `"closed"`): html: the properties panel.
- `gps` (boolean, default `true`): html: the live map (needs a model with a location; the page has none without).
- `compass` (boolean, default `true`): html: the compass rose and button.
- `marks` (boolean, default `true`): html: people on site can mark issues, add a note or a photo and send the file back (needs gps).
- `headingUp` (boolean, default `false`): html: start with the map turned the way the device faces.
- `nearbyMode` (boolean, default `true`): html: the Nearby row.
- `nearby` (number, 5..500, default `25`): html: the radius Nearby starts with.
- `photos` (boolean, default `false`): html: embed the photos.
- `links` (boolean, default `true`): html and pdf: the links of each issue (format 2: the record in its own system, documents; https, http and mailto only). false leaves them out.
- `progress` (boolean, default `false`): html: site progress capture (needs a 4D plan).
- `pictures` (string, `none` / `area` / `issues` / `both`, default `"both"`): html: the 3D pictures the viewer draws into the page. area: one 3D overview of the region. issues: a picture per issue, shown when its pin is clicked and in the properties panel (the first 60 of a page). both: the two. none: a page with the plan only.
- `look` (string, `cutaway` / `current` / `solid` / `ghost` / `xray` / `glow` / `seethrough`, default `"cutaway"`): html (and the 3D pictures of the pdf): how the plan and the 3D pictures are drawn. cutaway: only what starts below a cut just above the highest issue, so roofs and upper decks do not hide the rooms. seethrough: the outside of the building (outer walls, or the shell) faded and grey, the inside and the elements of the issues solid. current: as the viewer shows it.
- `model3d` (string, `none` / `near`, default `"none"`): html: none (default) or near. near packs the parts within model3dRadius metres of each issue into the page as an interactive 3D model. It needs the live page (gps) and adds about 1 MB.
- `model3dRadius` (number, 1..30, default `5`): html with model3d near: the metres round each issue, 1 to 30 (default 5).
- `summary` (boolean, default `true`): pdf: a summary page first.
- `page` (string, `A4` / `Letter`, default `"A4"`): pdf: page size.
- `pdfPhotos` (boolean, default `true`): pdf: the photos.
- `sitePlan` (boolean, default `true`): pdf: a small plan of the pins around each issue.
- `modelViews` (boolean, default `true`): pdf: a 3D picture of the model for an issue that has no stored snapshot.
- `captions` (array, optional): Short text beside each pin: number, id (external id, serial or element tag), tags, title (cut at 24 characters) and at most one property such as Field.Area. Never a person unless a person property is named; private properties and e-mail addresses are never printed.
- `priorityFirst` (boolean, default `false`): html: the open priority 1 issues (1, P1, immediate, critical, urgent) are the tasks to do now and every other issue is "if time", by priority and then by the shortest walk (issues.overhead dispatch with dispatchAll). Nothing changes when no issue, or every issue, is priority 1.
- `perLevel` (boolean, default `false`): html: one page per level, in one zip with an index.

Needs: model.

**`issues.filter`**: Issues: filter where. Filter the issue list and the pins by a query. An empty query clears the filter.

- `where` (string, default `""`): Issue query, such as status = 'Open' AND Field.Area = 'North'. Empty clears the filter.

Needs: viewer.

**`issues.importUpdates`**: Issues: import field updates. Status sync back: read the updates files crews saved from field pages (xray-issue-updates/2; /1 is still read), merge them (the latest mark of an issue wins; different statuses of one issue are listed as conflicts) and write one table per source system, updates-<source>.csv and .json (updates-unsourced for issues with no source), with externalId, status (mapped by statusMap), note, time, record link and guid, plus updates-summary.json. With --issues the entries are matched to that list: the record link is the one of the issue (source.recordUrl of the import) and entries that are not in the list are reported. Changes no issue. CSV cells that a spreadsheet would run as a formula get a quote mark in front.

- `file` (array, required): The updates files; on the command line give --param file=... once per file. Each at most 5 MB and 10,000 entries.
- `statusMap` (string, optional): What each status is called in the source system, such as done:Closed,constrained:On hold,question:Needs info. The older names blocked and info are read as constrained and question. Default: done, notdone, constrained, question.

Needs nothing but itself.

**`issues.overhead`**: Issues: export overhead view (SVG or HTML). The model seen from above, north up: each element as its outline (the convex hull of its vertices, at most 24 points) in its own colour, lighter the higher its top, painted from low to high, with the numbered pins of the issues in a region coloured by type (in the viewer, by the active colour rule), a legend, scale bar and north arrow. Writes a standalone SVG, or one HTML file with the SVG and a sortable table of the issues (hover a row to mark its pin, click a pin to jump to its row) and a collapsible properties panel on the right with the selected issue's details (panel; panes sets the starting layout, and the viewer of the page can show, hide and resize the plan, the 3D picture and the panel); with gps (html, georeferenced models only) the HTML is a live map page that makes no network request: device position with walking direction and trail, a compass rose, Heading up, distance, bearing and a direction funnel to an issue, pins that merge into count bubbles where they overlap, directions. The file name is <model>-issues-<region>.<svg\|html>. No private properties and no names of people (assignee, authors, comment authors, property values that name a person) unless the viewer's people opt-in is on; never a token or key. A subset of the issues: where (the issue query language: Type, Status, Priority, Level, unit, Field.Area...), near with radius (metres in plan, optionally on the level of the reference), region bbox:x0,y0,x1,y1; splitBy writes one file per level, unit, type, priority, status or property value, plus an index.html with the counts (in the viewer one zip). On the command line the issues come from --issues FILE.bcfzip, or a CSV or JSON list that is imported on the fly (--issues list.json), and the outlines from the vertices of the model; there is no filter state, so every issue is used. In a script: export issues.overhead(format = "html", where = "Priority = 'High'") (a downloaded file only: nothing stored changes).

- `region` (string, default `"model"`): model, level:<storey name>, cell:<scheme>/<key> (a partition cell, such as cell:tagPrefix/20), bbox:x0,y0,x1,y1 (a rectangle of the plan in IFC metres, such as bbox:0,0,40,25), or box (the section box, in the viewer).
- `bbox` (string, optional): A rectangle of the plan on top of the region, x0,y0,x1,y1 in IFC metres (such as 0,0,40,25): with region=level:<name> the map is that part of that level; with splitBy=level each level page is cut to it. Only the elements and issues inside it are shown.
- `grid` (string, optional): An area between grid lines on top of the region: A-C/1-4 (between axes A and C one way and 1 and 4 the other), A-C (the whole length the other way), or <grid name>:A-C/1-4 when the model has several grids. Elements that overlap it and issues inside it (or within 0.3 m of its edge) are shown. Needs IfcGrid in the file; not with bbox.
- `where` (string, optional): Keep the issues that pass this query, on top of the region: Type = 'RFI', Status = 'Open' AND Priority IN ('High', 'Critical'), Level = 'Deck', unit = '20', Field.Area = 'North'. The columns are those of the issues table; xray ops show issues.related lists the relations.
- `near` (string, optional): Keep the issues within radius metres (in plan) of this: an issue (#12, ABC-123, a title, a guid), an element (tag, name or GlobalId) or a point "x,y,z" or "x,y" (IFC metres). The plan shows the square around it.
- `radius` (number, 0.., optional): Metres, with near.
- `sameLevel` (boolean, default `false`): With near: only the issues on the level of the reference.
- `splitBy` (string, optional): One file per value of level, unit, part, cell, type, priority, status or a property such as Field.Area (or, with dispatch, task: one sheet per task issue), named <model>-<value>-<look>.<ext>, and an index.html with the counts. On the command line --out is then a directory; in the viewer the files come as one zip.
- `dispatch` (string, optional): Dispatch mode: send one person to do a necessary task and show the rest as opportunistic. A where filter that picks the task issues among the subset (Type = 'Fire damper' AND Status = 'Open'), or a list of pin numbers (12, 15), or ids: and pin numbers, external ids or guids. The issues of the subset within dispatchRadius metres in plan of a task (on the level of the task unless dispatchLevels = all) are opportunistic ("if time"); everything else is left off the page. Task pins are drawn large and solid, opportunistic ones small and light; the table lists the tasks first and then the others by distance to the nearest task ("6 m from #12"); the title says "Task #12 — Fix fire damper (and 4 nearby if time)"; the region frames the tasks and their radius. Each issue of the public data block gets role (task or opportunistic) and, for opportunistic, distance and nearTask. With splitBy = task there is one page per task. Not with near.
- `dispatchRadius` (number, 0..5000, optional): With dispatch: metres in plan round a task within which an issue is opportunistic. Default 15.
- `dispatchLevels` (string, `same` / `all`, optional): With dispatch: same (default) keeps only the opportunistic issues on the level of their task, all takes any level.
- `dispatchAll` (boolean, default `false`): With dispatch: every other issue of the subset is "if time", at any distance and on any level, so nothing is left off and the region stays as it is. The walking order takes all the tasks first, then one route through the rest: by priority (1, then high, medium, low), the shortest walk within each. Not with dispatchRadius or dispatchLevels.
- `dispatchOrder` (string, `walk` / `given` / `distance`, optional): With dispatch: walk (default) lists the opportunistic issues as a walking route from their task (nearest neighbour, then 2-opt, on the distance along the building grid; NOT a path around walls), and draws it on the plan; the work and walking times it works with are in the data block and decide what fits a timeBudget; given keeps the order of ids, the tasks first and the rest if time (the dispatch planner writes such pages); distance lists them by distance to the nearest task.
- `proforma` (string, optional): Walking order: the pro forma work minutes by issue type for issues without their own estimate, such as Punch:30,RFI:5,*:20 (* is every other type). Added to the defaults RFI 10, Punch 20, Inspection 15, Work order 45, Defect 20, Clash 15, * 15.
- `estimateFrom` (string, optional): Walking order: an issue property (Set.Name) that holds the work estimate, in minutes or as a duration such as PT45M. Read before the property Issue.Estimate (the estimate of xray-issue-import/2). Private properties are refused.
- `walkSpeed` (number, 0.1..5, optional): Walking order: metres per second for the walking time. Default 1.0. Stairs and ladders are not modelled; a change of level counts as 30 m.
- `timeBudget` (number, 1..100000, optional): Walking order: minutes available, such as 240. If-time stops that do not fit are marked beyond budget and left off the route; the tasks always stay.
- `title` (string, optional): The title of the page and the title block. {group} and {model} are replaced.
- `fileName` (string, optional): A template for the file name without folders: {model} {region} {group} {look} {job} {n}, such as {model}-{group}-open. The extension is added.
- `filter` (boolean, default `true`): Apply the current filter and pin rules of the Issues panel (viewer). False: every issue in the region.
- `format` (string, `svg` / `html`, default `"svg"`): svg: the plan alone with its title block. html: the SVG and a sortable table in one file that works offline.
- `props` (array, optional): Issue properties for the table of the HTML, such as Field.Specialty. Private properties are left out.
- `gps` (boolean, default `false`): html only, needs a model with a location (IfcMapConversion in a UTM system, IfcSite latitude and longitude, or in the viewer a map location set by hand): the page embeds the transform and each issue's latitude and longitude and gets You are here (the device position drawn on the plan with its accuracy, the direction you are walking and a short trail), a compass rose and Heading up, distance, bearing and a direction funnel to a selected issue, Next nearest open issue, count bubbles for overlapping pins, a Directions link per issue, and a calibration (I'm at this pin). The page makes no network request; the position, course and trail stay in the page.
- `nearby` (number, 5..500, default `25`): With gps: the radius in metres (5 to 500) that the Nearby mode of the page starts with. Nearby flips through the issues within the radius of the device position (Near me) or of an issue (Near this), nearest first, with Prev and Next, swipe, the arrow keys or [ and ]; the page also offers 10, 25, 50 and 100 m. Default 25. Without gps it does nothing.
- `nearPin` (integer, 1.., optional): With gps: the number of an issue (its pin number, as in the table, such as 12): the page opens in Nearby anchored on that issue ("Near #12"), the radius circle around its pin, ready to flip through the work near it. The anchor stays locked while you flip. Ignored with a warning when the page has no pin with that number. Without gps it does nothing.
- `ids` (array, optional): Only these issues: pin numbers (12 or #12), external ids or guids. Combines with where, near and the region.
- `captions` (array, optional): A short text beside each pin on the plan and in the pages: number, id (external id, serial or the tag of its element), tags, title (cut at 24 characters) and at most one property such as Field.Area. Never a person unless a person property is named; private properties and e-mail addresses are never printed. Pins that would be covered are left unlabelled (hover shows them).
- `compass` (boolean, default `true`): html with gps: the compass rose and button (default true).
- `headingUp` (boolean, default `false`): html with gps: start with the map turned the way the device faces.
- `nearbyMode` (boolean, default `true`): html with gps: the Nearby mode (a single compact row: previous, "3 of 7 - 18 m NE", next, radius).
- `marks` (boolean, default `true`): html with gps: people on site can mark issues, add a note or a photo and send the file back.
- `model3d` (string, `none` / `near`, default `"none"`): html with gps, in the viewer: near packs the parts within model3dRadius metres of each issue, on its level, into the page as a 3D model that opens from the picture and can be turned and cut. It adds the viewer code, about 0.2 MB, and the model, up to 1 MB. none: no model.
- `gridLines` (boolean, default `true`): Draw the grid lines of the model on the plan (default true).
- `units` (boolean, optional): Draw the outlines of the units (partition) on the plan. Default: when the model has partitions.
- `cells` (boolean, optional): Draw the outlines of the cells (partition) on the plan. Default: when the model has partitions.
- `areaCamera` (string, `frame` / `current`, default `"frame"`): With render, in the viewer: the camera of the overview picture, a 3/4 view framed on the region (frame) or the view as it is now (current).
- `model3dRadius` (number, 1..30, default `5`): With model3d near: the metres round each issue, 1 to 30. The dialog offers 3, 5 and 10. A model with more than 150,000 triangles (too many for a phone) is made smaller in steps, and the log says how; the size of the file is not limited.
- `look` (string, `current` / `solid` / `ghost` / `xray` / `glow` / `cutaway` / `seethrough`, default `"current"`): How the plan is drawn, after the display modes of the viewer: seethrough (the outside of the building, by the studio's See-through target or the shell, faded and grey; the inside and the elements the issues are anchored to solid), solid (the plan as it is), ghost (pale translucent fills with thin outlines, the elements the issues are anchored to solid), xray (dark ground, outlines only that build up where elements overlap, anchored elements brighter), glow (dark ground, everything dim, anchored elements and pins glow), cutaway (only elements that start below a cut height, so roofs and upper decks do not hide the grade). current: the display mode of the viewer, solid without one.
- `cut` (number, optional): look cutaway: the cut elevation in metres (IFC z). Default: the highest issue plus 1.5 m.
- `render` (boolean, default `false`): Draw the 3D pictures into the HTML, with the same code as the viewer's HTML export. The viewer draws them with its own renderer (the on-screen view is put back afterwards); the command line needs Playwright with Chromium (xray run issues.overhead --render) and also writes the PNG files <name>-3d.png (the area picture, pins burned in) and <name>-split.png (plan and 3D side by side). The HTML gets the 3D area picture (3/4 view framed on the region, in the look, with the pins over it) and, with shots, a picture per issue. The index of a splitBy gets a thumbnail of each split picture on the command line.
- `area` (boolean, optional): With render: the 3D overview picture of the region in the HTML. False: no overview (with shots, only the pictures of the issues).
- `png` (boolean, optional): With render, command line only: write the PNG files (<name>-3d.png, <name>-split.png and, with shots, <name>-shots/<pin number>.png). Default true there. The viewer writes none: its pictures are inside the HTML.
- `width` (integer, 320..4096, optional): With render on the command line: width of the PNG files in pixels (before scale). Default 1600.
- `height` (integer, 320..4096, optional): With render on the command line: height of the PNG files in pixels (before scale). Default 1000.
- `scale` (integer, 1..2, optional): With render on the command line: device pixels per pixel, 1 or 2 (2 draws the 3D at twice the size: slow on a machine without a GPU). Default 1.
- `shots` (boolean, optional): With render: also a 3D picture of each issue, in the HTML (a click on a pin shows it) and, with png, as <name>-shots/<pin number>.png (960 x 600). Default false.
- `shotLimit` (integer, 1..500, optional): With render and shots: at most this many issues get a picture (the first pins of the file). Default 60.
- `panes` (string, `both` / `plan` / `3d`, default `"both"`): html: which panes the page starts with, the 2D plan, the 3D picture (a file made with render has one) or both. The viewer of the page can show and hide them from the layout bar in its header and drag the dividers; the layout is kept in that browser.
- `panel` (string, `open` / `closed` / `none`, default `"closed"`): html: the properties panel on the right (the selected issue's number, title, type, status, priority, level, area, position, description, dates and property sets, as key : value groups, and its own picture when the file has shots; Previous and Next follow the table). open: starts open; closed: starts collapsed to an edge tab and opens when an issue is selected; none: no panel and none of its data in the file. People (assignee, author, comment authors) and property values that name a person (assignee, owner, inspector, created by, contact, e-mail, phone) are in the file only when the export opts in to people; tokens and keys never.
- `progress` (boolean, default `false`): html: field progress capture for the 4D schedule. The page lists, for the selected pin, the activities of the 4D plan whose elements stand nearest, and lets the person on site mark one Started, Installed or N % with today's date and a note. The marks stay in the page (localStorage), work offline, and leave only as a .progress.json the person saves (activity codes, states, dates, notes: no position, no name). The viewer reads that file (4D tab, Site progress). Needs the plan of the 4D tab or progressPlan. Activity level, not element level. Default false.
- `updates` (boolean, default `false`): html with the panel: status sync back. In the properties panel of an issue the person on site marks it Done, Not done, Constrained (with a reason) or Question (or clears the mark), with an optional note of up to 500 characters; the mark shows on the pin and the row. The marks stay in the page (localStorage), work offline, and leave only as <page>-updates.json (xray-issue-updates/2: no name of a person). Read it with issues.importUpdates or drop it on the issues list of the viewer. Default false.
- `progressPlan` (object, a file, optional): With progress: a 4D plan file (.4d.json from xray-4d plan) to take the activities from. Implies progress. The plan of the 4D tab when absent.
- `since` (object, a file, optional): What is new since the last pack: an issues-state.json that an earlier issues.overheadBatch wrote (command line --since FILE\|DIR, a folder means DIR/issues-state.json). Each issue is matched by its source and external id (an issue list that is imported again has new guids; without an external id the guid), and the page marks it: a solid ring round the pin for new, a dashed ring for changed (what a page shows of it differs, such as the status: the table says "Changed (was Open)"), the meta strip says "Since <date>: 3 new · 2 changed · 1 no longer listed", the table has a sortable Since column, a checkbox "New and changed only" hides the rest, and a list under the table names the issues no longer listed (number, title, last status). A page of a file the earlier pack had compares with that file; else the issues of the earlier pack that are in no list now are the ones gone. A file of another format is refused; another model name is only noted. Without since the pages are as always. The result has since: { date, new, changed, gone }.
- `changedOnly` (boolean, default `false`): With since: keep only the new and changed issues on the page (the list of issues no longer listed stays). Refused without since.
- `photos` (boolean, default `false`): html with the panel: embed the photos of each issue in the page (the Picture group shows thumbnails, a tap opens a larger one): the flattened pictures with their captions, downsized to 1024 px JPEG data. Default false: nothing of a photo is read or embedded. Photos are never in the SVG. On the command line only pictures of 1024 px or less can be embedded.
- `links` (boolean, default `true`): html with the panel: show the links of each issue (format 2: the record in its own system, documents; https, http and mailto only) in the Links group. false leaves them out.

Needs: model.

**`issues.overheadBatch`**: Issues: export many overhead views (a job list). Many overhead views in one run: the model and the issues are read once and each job writes its files, then an index.html lists them with their counts (in the viewer one zip). A job is { name, where, region, bbox, grid, near, radius, sameLevel, splitBy, dispatch, dispatchRadius, dispatchLevels, dispatchAll, dispatchOrder, proforma, estimateFrom, walkSpeed, timeBudget, look, format, gps, props, title, fileName, cut, render, area, png, width, height, scale, shots, shotLimit, panes, panel, nearby, nearPin, changedOnly } with the meaning of issues.overhead (render: true draws the 3D pictures, in the viewer with its own renderer and on the command line with a headless browser that also writes PNG files; --render turns it on for every job that does not say render: false); the list is jobs, or a JSON file (jobsFile) that is a list of jobs or { "defaults": {...}, "jobs": [...] }, where each job takes the defaults it does not set. On the command line: xray batch jobs.json --issues list.json --out dir/ model.ifc.

- `jobs` (array, optional): The jobs, as data.
- `jobsFile` (object, a file, optional): A JSON file with the jobs. In the viewer the file picker opens.
- `filter` (boolean, default `true`): Apply the current filter and pin rules of the Issues panel (viewer). False: every issue.
- `render` (boolean, default `false`): The default of render (the 3D pictures) for the jobs that do not set it (command line: xray batch jobs.json --render). See issues.overhead.
- `area` (boolean, optional): The default of area (the 3D overview picture) for the jobs that do not set it (true). See issues.overhead.
- `shots` (boolean, optional): The default of shots (a 3D picture per issue) for the jobs that do not set it (false). See issues.overhead.
- `shotLimit` (integer, 1..500, optional): The default of shotLimit for the jobs that do not set it (60). See issues.overhead.
- `panes` (string, `both` / `plan` / `3d`, optional): The default of panes for the jobs that do not set it (both). See issues.overhead.
- `panel` (string, `open` / `closed` / `none`, optional): The default of panel for the jobs that do not set it (closed). See issues.overhead.
- `photos` (boolean, optional): The default of photos for the jobs that do not set it (false). See issues.overhead.
- `links` (boolean, optional): The default of links for the jobs (true). See issues.overhead.
- `progress` (boolean, optional): The default of progress (field progress capture) for the jobs that do not set it (false). See issues.overhead.
- `updates` (boolean, optional): The default of updates (crews mark issues done, constrained and so on) for the jobs that do not set it (false). See issues.overhead.
- `progressPlan` (object, a file, optional): A 4D plan file for the progress of every job. See issues.overhead.
- `nearPin` (integer, 1.., optional): The default of nearPin (the pin number a GPS page starts in Nearby on) for the jobs that do not set it. See issues.overhead.
- `nearby` (number, 5..500, optional): The default of nearby (the radius in metres of the Nearby mode of a GPS page, 25) for the jobs that do not set it. See issues.overhead.
- `model3d` (string, `none` / `near`, default `"none"`): The default of model3d for the jobs that do not set it (none). See issues.overhead.
- `model3dRadius` (number, 1..30, default `5`): The default of model3dRadius for the jobs that do not set it (5). See issues.overhead.
- `since` (object, a file, optional): An issues-state.json of an earlier pack (every batch writes one next to index.html, in the viewer inside the zip): each page marks what is new and changed since it and lists what is no longer listed, and the index counts them per file. See issues.overhead. Command line: --since FILE\|DIR.
- `changedOnly` (boolean, optional): The default of changedOnly (only the new and changed issues on each page, with since) for the jobs that do not set it. Refused without since.
- `zipName` (string, optional): In the viewer: the file name of the zip (default the model name and batch).

Needs: model.

**`issues.photoAdd`**: Issues: add a photo. Add a picture to an issue, with a caption and an optional markup layer (arrows, circles, lines, text, as fractions of the picture). In the viewer the picture is made upright, scaled to 2048 px and re-encoded without Exif. On the command line (--issues FILE.bcfzip, written under --out) the file must be a JPEG that is upright, at most 2048 px on the long side; Artist, serial numbers, maker notes and the like are cut out of the Exif block, the time and position of the photo stay; a picture that needs more is refused with the reason.

- `issue` (integer, 1.., required): The number of the issue (its pin number, #7 in the list).
- `file` (object, a file, optional): The picture, a JPEG (or PNG in the viewer). In the viewer the file picker opens when it and data are absent.
- `data` (string, optional): The picture as base64 instead of a file.
- `caption` (string, default `""`): The caption. May be empty.
- `takenAt` (string, optional): When the picture was taken, an ISO time. Now when absent.
- `markup` (array, optional): Marks over the picture: {kind: arrow\|circle\|pen\|text, colour: "#rrggbb", points: [[x, y], ...] (0..1, x right, y down), text}.

Needs nothing but itself.

**`issues.photoList`**: Issues: list the photos of an issue. The photos of one issue: id, caption, time, size and the number of marks. The pictures themselves are not in the result.

- `issue` (integer, 1.., required): The number of the issue (its pin number, #7 in the list).

Needs nothing but itself.

**`issues.photoRemove`**: Issues: remove a photo. Remove one photo from an issue, by the id issues.photoList gives. In the viewer the removal can be undone.

- `issue` (integer, 1.., required): The number of the issue (its pin number, #7 in the list).
- `id` (string, required): The id of the photo, or its first characters when they are unique.

Needs nothing but itself.

**`issues.pinsColour`**: Issues: colour pins by. Colour the pins of the issues by Type, Status, Level, a property (Set.Prop, such as Field.Specialty) or a location role (unit, part, cell). The legend follows.

- `by` (string, required): Type, Status, Level, Set.Prop, or a location role such as unit.

Needs: viewer.

**`issues.pinsHide`**: Issues: hide pins where. Hide the pins of the issues that match a query. The list is not changed.

- `where` (string, required): The issues to hide. Issue query, such as Type = 'RFI' or Field.Specialty = 'Electrical' AND unit = '20'.

Needs: viewer.

**`issues.pinsOnly`**: Issues: show only pins where. Show only the pins of the issues that match a query; every other pin is hidden. The list is not changed.

- `where` (string, required): The only issues whose pins show. Issue query, such as Type = 'RFI' or Field.Specialty = 'Electrical' AND unit = '20'.

Needs: viewer.

**`issues.pinsReset`**: Issues: reset pins. Show all pins again and colour them by type. The list filter stays.

- No parameters.

Needs: viewer.

**`issues.pinsShow`**: Issues: show pins where. Show the pins of the issues that match a query again (also those an earlier hide took out).

- `where` (string, required): The issues to show. Issue query, such as Type = 'RFI' or Field.Specialty = 'Electrical' AND unit = '20'.

Needs: viewer.

**`issues.related`**: Issues: find related to. The issues of a type that stand in a relation to a reference issue or element: on the same level, unit, part, cell, zone or system, with the same value of a property (Set.Prop), or within N metres (3D, or in plan). The reference is an external id (ABC-123), a pin number (#12), a BCF index, a guid, a title, or an element tag, name or GlobalId. On the command line the issues come from --issues FILE.bcfzip (alias --bcf) and a table with the distance goes to standard error.

- `ref` (string, required): The reference: ABC-123, #12, a title, or an element tag, name or GlobalId. Two matches is an error that lists them.
- `relation` (string, required): level, unit, part, cell, zone, system, distance, planDistance, or a property such as Field.Area.
- `within` (number, 0.., optional): Metres, for distance and planDistance.
- `types` (array, optional): Topic types to keep, such as Inspection. All types when absent.

Needs: model, issues.

**`issues.report`**: Issues: PDF sheets. The PDF report of issues: a summary page (counts and the table) and one sheet per issue with the 3D view, the plan, the photos, a small plan of the pins around it and its fields. ids chooses the issues (the list as shown when absent); summary false leaves out the cover.

- `ids` (array, optional): Issues by pin number (12 or #12), external id or guid.
- `summary` (boolean, default `true`): A summary page first.
- `page` (string, `A4` / `Letter`, default `"A4"`): Page size.
- `photos` (boolean, default `true`): The photos of each issue.
- `links` (boolean, default `true`): The links of each issue (format 2: the record in its own system, documents) as clickable lines.
- `sitePlan` (boolean, default `false`): A small plan of the pins around each issue.
- `modelViews` (boolean, default `true`): An issue with no stored snapshot gets a 3D picture of the model, drawn by the viewer: its saved view, else its element, else its pin.
- `look` (string, `cutaway` / `seethrough`, default `"cutaway"`): How the 3D pictures and the small plans are drawn: cutaway (roofs and upper floors off) or seethrough (the outside of the building faded, the inside and the issue elements solid).
- `planSection` (boolean, default `false`): A plan and a section of the model at each issue (slower).
- `title` (string, optional): The title of the cover.
- `fileName` (string, optional): The file name without .pdf (default xray-issues, the model and the time).
- `captions` (array, optional): Short text beside each pin: number, id (external id, serial or element tag), tags, title (cut at 24 characters) and at most one property such as Field.Area. Never a person unless a person property is named; private properties and e-mail addresses are never printed.

Needs: model, viewer.

**`issues.select`**: Issues: select issues. Select issues in the Issues list (the multi-selection): by number, within a radius of an issue on the same level, by a query, or all shown. The selection is what "Export for the field" starts from. mode: replace (default), add, remove or toggle. On the command line there is no list, so the matches are only reported.

- `ids` (array, optional): Issues by pin number (12 or #12), external id or guid.
- `near` (string, optional): An issue (#12, an id, a guid), an element tag or a point "x,y,z": select the issues within radius metres in plan.
- `radius` (number, 0.., optional): Metres, with near.
- `sameLevel` (boolean, default `false`): With near: only the issues on the level of the reference.
- `where` (string, optional): Select the issues that pass this query, such as Status = 'Open' AND Priority = 'High'.
- `all` (boolean, default `false`): Select every issue the list shows.
- `clear` (boolean, default `false`): Clear the selection.
- `mode` (string, `replace` / `add` / `remove` / `toggle`, default `"replace"`): How the matches change the selection.

Needs: model.

**`issues.selection`**: Issues: read the selection. The issues selected in the Issues list: number, title, status and level of each.

- No parameters.

Needs: model.

**`issues.split`**: Issues: overhead and 3D split screen. Put the overhead plan of the issues beside the live 3D view (left and right on a desktop, top and bottom on a phone or a narrow window), with a draggable divider. The pins show in both panes with the same numbers and colours; selecting one in either pane or in the Issues list highlights it in both, frames it in 3D and centres it on the plan; the 3D camera shows on the plan as a glyph with its view cone. on = false restores the normal layout. The ratio (the share of the 3D view, 0.2 to 0.8) is kept in the browser.

- `on` (boolean, default `true`): true opens the split, false closes it.
- `ratio` (number, 0.2..0.8, optional): The share of the stage the 3D view takes, 0.2 to 0.8. Kept in the browser when absent.

Needs: viewer.

### Markup

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `markup.json` | export | no | palette, mcp, script |
| `markup.new` | write | no | palette, mcp |
| `markup.pdf` | export | no | palette, mcp, script |
| `sheets.back` | view | no | palette, mcp, script |
| `sheets.open` | write | no | palette, mcp |

**`markup.json`**: Drawings: export JSON of all views with drawings. Downloads the views that have drawings, with the drawings, as one JSON file. Viewer only: the views live in the browser.

- No parameters.

Needs: viewer, model.

**`markup.new`**: Drawings: draw on the current view. Starts a set of drawings on the current view (the view is captured, the drawing tools open).

- `title` (string, optional): Title of the set; the next free one when empty.

Needs: viewer, model.

**`markup.pdf`**: Drawings: export PDF of all views with drawings. Downloads a PDF of the views that have drawings: the clean view, the marked view and a table. Viewer only: it draws the views.

- No parameters.

Needs: viewer, model.

**`sheets.back`**: Sheets: back to the model. Close the sheet view and return to the 3D model

- No parameters.

Needs: viewer.

**`sheets.open`**: Sheets: open a PDF. Open a PDF drawing as sheets (the model stays loaded)

- `file` (object, a file, optional): The PDF drawing. The file picker opens when absent.

Needs: viewer, model.

### Model

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `model.add` | write | yes | palette, cli, mcp |
| `model.info` | read | yes | palette, cli, mcp, script |
| `model.open` | write | yes | palette, cli, mcp |
| `model.remove` | write | yes | palette, cli, mcp |
| `model.summary` | read | yes | palette, cli, mcp, script |

**`model.add`**: Model: add a file. Adds an IFC file to the open model, so that the files are one model. Selection, hides, views and sets stay.

- `path` (string, optional): The file: a path relative to the page in the viewer, a file path on the command line. Not over MCP: give a url.
- `url` (string, optional): The address of the file, http or https. A file of another site is read only after the person confirms.

Needs: model.

**`model.info`**: Model information. Files, element and storey counts and the IFC classes of the open model.

- No parameters.

Needs: model.

**`model.open`**: Model: open a file. Opens an IFC (.ifc, .ifczip) or glb file as the model, in place of the open one. Give a path or a url, not both.

- `path` (string, optional): The file: a path relative to the page in the viewer, a file path on the command line. Not over MCP: give a url.
- `url` (string, optional): The address of the file, http or https. A file of another site is read only after the person confirms.

Needs nothing but itself.

**`model.remove`**: Model: remove a file. Takes one file out of the open model. The last file cannot be removed: open another model instead.

- `name` (string, required): The file name as the Models list shows it.

Needs: model.

**`model.summary`**: Model summary by partition. The location schemes of the model (storeys, units, bays, chainage) with their cells and the number of elements in each. Computes the partitions on first use.

- `scheme` (string, optional): Only this scheme, with the three most common classes of each cell.

Needs: model, partitions.

### Modes

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `explode.set` | view | no | palette, mcp, script |
| `hover.toggle` | view | no | palette, mcp, script |
| `imaging.cycle` | view | no | palette, mcp, script |
| `mode.behind` | view | no | palette, mcp, script |
| `mode.behind.cycleTreatment` | view | no | palette, mcp, script |
| `mode.peel` | view | no | palette, mcp, script |
| `mode.peel.grow` | view | no | palette, mcp, script |
| `mode.peel.shrink` | view | no | palette, mcp, script |
| `mode.set` | view | no | palette, mcp, script |
| `section.clear` | view | no | palette, cli, mcp, script |
| `section.fitSelection` | view | no | palette, cli, mcp, script |
| `section.toggleBox` | view | no | palette, mcp, script |
| `section.togglePlane` | view | no | palette, mcp, script |

**`explode.set`**: Exploded view. Explodes the selection (or the elements around a single selected element), collapses it, or toggles.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer, model.

**`hover.toggle`**: Toggle hover info. Show or hide the element card that appears when the pointer rests on an element.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer.

**`imaging.cycle`**: Imaging: next style (standard, radiograph, MRI). Steps the render style through standard, radiograph and MRI (a style other than standard also switches x-ray on). With a style given, sets it.

- `style` (string, `standard` / `radiograph` / `mri`, optional): The style to set; the next one when absent.

Needs: viewer.

**`mode.behind`**: Behind-only view. Switches the behind-only view on or off: only what lies behind the cut plane is drawn.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer.

**`mode.behind.cycleTreatment`**: Behind-only: next front treatment. Steps the treatment of what is in front of the cut plane: cut, ghost, or cut + cap. With a treatment given, sets it.

- `treatment` (string, `cut` / `ghost` / `cut + cap`, optional): The treatment to set; the next one when absent.

Needs: viewer.

**`mode.peel`**: Partial peelback. Switches the partial peelback on or off: a window around the focus that removes what is in front of it.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer.

**`mode.peel.grow`**: Peelback: grow window. Makes the peelback window larger (radius up to 10 m).

- `factor` (number, 1.01..4, default `1.25`): The radius is multiplied by this.

Needs: viewer.

**`mode.peel.shrink`**: Peelback: shrink window. Makes the peelback window smaller (radius down to 0.02 m).

- `factor` (number, 0.25..0.99, default `0.8`): The radius is multiplied by this.

Needs: viewer.

**`mode.set`**: Display mode. Switches the display mode: solid, ghost, radiograph, glow, cutaway or seethrough (the buttons of the top bar).

- `mode` (string, `solid` / `ghost` / `radiograph` / `glow` / `cutaway` / `seethrough`, required): The mode.

Needs: viewer, model.

**`section.clear`**: Section: clear. Switches the section box and plane off.

- No parameters.

Needs: viewer.

**`section.fitSelection`**: Section box: fit to selection. Fits the section box to the selection, else the model.

- No parameters.

Needs: viewer, model.

**`section.toggleBox`**: Section box: toggle. Switches the section box on (fitting it to the selection or the model when it has none yet) or off.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer.

**`section.togglePlane`**: Section plane: toggle. Switches the section plane on or off.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer.

### Navigation

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `nav.historyBack` | view | no | palette, mcp, script |
| `nav.historyForward` | view | no | palette, mcp, script |
| `nav.nextSelected` | view | no | palette, mcp, script |
| `nav.prevSelected` | view | no | palette, mcp, script |
| `nav.storeyDown` | view | no | palette, mcp, script |
| `nav.storeyUp` | view | no | palette, mcp, script |
| `nav.zoomIn` | view | no | palette, mcp, script |
| `nav.zoomOut` | view | no | palette, mcp, script |

**`nav.historyBack`**: Previous view. Return to the camera pose before the last view change. Up to 50 poses.

- No parameters.

Needs: viewer, model.

**`nav.historyForward`**: Next view. Go forward again to the camera pose you stepped back from.

- No parameters.

Needs: viewer, model.

**`nav.nextSelected`**: Next selected element. Fly the camera to each selected element in turn, without changing the selection.

- No parameters.

Needs: viewer, model, selection.

**`nav.prevSelected`**: Previous selected element. Fly the camera to the previous selected element in the turn, without changing the selection.

- No parameters.

Needs: viewer, model, selection.

**`nav.storeyDown`**: Storey down. Move the camera target to the next storey below. In Walk mode: move the eye to the next storey down.

- No parameters.

Needs: viewer.

**`nav.storeyUp`**: Storey up. Move the camera target to the next storey above. In Walk mode: move the eye to the next storey, same spot and eye height.

- No parameters.

Needs: viewer.

**`nav.zoomIn`**: Zoom in. Move 15 % closer to the camera target.

- `steps` (integer, 1..20, default `1`): How many key presses to do.

Needs: viewer, model.

**`nav.zoomOut`**: Zoom out. Move 15 % further from the camera target.

- `steps` (integer, 1..20, default `1`): How many key presses to do.

Needs: viewer, model.

### Panels

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `focus.nextRegion` | view | no | palette |
| `focus.prevRegion` | view | no | palette |
| `sheets.list` | view | no | palette, mcp, script |

**`focus.nextRegion`**: Focus next region. Move keyboard focus to the next region: 3D view, left sidebar, right sidebar, top bar.

- No parameters.

Needs: viewer.

**`focus.prevRegion`**: Focus previous region. Move keyboard focus to the previous region.

- No parameters.

Needs: viewer.

**`sheets.list`**: Views: show the sheet pages. Open the Views tab on the filter On sheets

- No parameters.

Needs: viewer.

### Partitions

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `partition.compute` | write | yes | palette, cli, mcp |
| `partition.locate` | read | yes | palette, cli, mcp, script |
| `partition.rename` | write | yes | palette, cli, mcp |

**`partition.compute`**: Partitions: compute location schemes. Divide the model by storey, unit, deck level, grid bay and chainage. Only the parameters you give change; the others stay as they were.

- `profile` (string, `building` / `plant` / `linear`, optional): Kind of model; detected when absent.
- `clusterGap` (number, m, 0.5..1000, optional): XY clusters: footprints nearer than this join (6 by default).
- `seedMaxLength` (number, m, 1..1000, optional): XY clusters: a footprint longer than this is not a seed (25 by default).
- `chainageBin` (number, m, 1..100000, optional): Chainage bin; chosen for at most 200 bins when absent.
- `corridor` (number, m, 1..100000, optional): Chainage: elements further from the alignment get no cell (50 by default).
- `bandMinGap` (number, m, 0.1..100, optional): Elevation bands: peaks nearer than this merge (1 by default).
- `tagPattern` (string, optional): Regular expression with a named group "unit" (and optionally "area") that confirms the tag prefix. Absent: keep the current one.
- `off` (array, optional): Scheme kinds to turn off.
- `on` (array, optional): Derived kinds to run although a file scheme covers their role.

Needs: model.

**`partition.locate`**: Partitions: where is it. The location path of an element, a point or a tag text. Computes the partitions on first use.

- `globalId` (string, globalId, optional): IFC GlobalId of an element.
- `point` (array, m, optional): x, y, z in IFC project coordinates.
- `tag` (string, optional): An engineering tag text.

Needs: model.

**`partition.rename`**: Partitions: rename a cell. Give a cell of a scheme your own name. A name you gave survives every re-run.

- `scheme` (string, required): Scheme id, such as xyCluster or tagPrefix.
- `cell` (string, required): Cell key within the scheme (the registry refuses a parameter named key).
- `name` (string, required): The new name.

Needs: model.

### Plant

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `plant.connected` | read | yes | palette, cli, mcp, script |

**`plant.connected`**: Plant: connected elements. The pipework, ducts and equipment next to the named elements (the script relation `connected to`), or after (`downstream`) or before (`upstream`) them when you say where the flow starts. Connections come from the ports of the file, or from ends that touch within the tolerance (the result says which). It uses bounding boxes, so it runs on the command line too.

- `of` (string, criteria, required): The elements to start from: a criteria text such as name contains 'P-101A', or one GlobalId.
- `direction` (string, `any` / `downstream` / `upstream`, default `"any"`): any: the elements directly connected. downstream or upstream: everything along the flow from the named elements; needs flowFrom.
- `flowFrom` (string, criteria, optional): Where the flow starts (a criteria text or one GlobalId); needed for downstream and upstream.
- `tolerance` (number, mm, 0..1000, default `20`): How close two ends must be to count as touching, when the file has no ports.
- `limit` (integer, 1..5000, default `500`): The most elements returned; the count says how many there are.

Needs: model.

### Point cloud

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `pointcloud.deviation` | view | no | palette, mcp, script |
| `pointcloud.open` | view | no | palette, mcp, script |
| `pointcloud.refine` | view | no | palette, mcp, script |
| `pointcloud.toggle` | view | no | palette, mcp, script |

**`pointcloud.deviation`**: Point cloud: compute deviation. Measures the distance of the point cloud to the model for a sample of the points and colours them by band. Needs an open point cloud.

- No parameters.

Needs: viewer, model, geometry.

**`pointcloud.open`**: Point cloud: open file. Opens a point cloud (.ply, .pcd, .xyz, .pts, .txt, .las or .e57) over the model. Without a file the file picker opens. The cloud lives in this session; it is not stored.

- `file` (object, a file, optional): The point cloud file. The file picker opens when absent.

Needs: viewer.

**`pointcloud.refine`**: Point cloud: refine alignment (ICP). Refines the alignment of the point cloud to the model with ICP. The alignment can be undone in the point cloud panel. Needs an open point cloud.

- No parameters.

Needs: viewer, model, geometry.

**`pointcloud.toggle`**: Point cloud: show / hide. Shows or hides the point cloud.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer.

### Presets

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `preset.apply` | view | no | palette, mcp, script |
| `preset.list` | read | no | palette, mcp, script |

**`preset.apply`**: Apply a preset. Applies a preset by id, name or key number: a look and a set of tool settings in one step.

- `preset` (string, required): Preset id, name or key number.

Needs: viewer, model.

**`preset.list`**: List presets. The ids, names and keys of the presets, and the one now applied.

- No parameters.

Needs: viewer.

### Script

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `scripts.delete` | write | no | palette, mcp |
| `scripts.get` | read | no | palette, mcp, script |
| `scripts.list` | read | no | palette, mcp, script |
| `scripts.rename` | write | no | palette, mcp |
| `scripts.save` | write | no | palette, mcp |

**`scripts.delete`**: Script: delete. Deletes one saved script. The run can be undone with ops.undoLast.

- `name` (string, required): The name of the saved script (scripts.list gives them).

Needs: viewer.

**`scripts.get`**: Script: read a saved one. The text of one saved script. The editor is left as it is.

- `name` (string, required): The name of the saved script (scripts.list gives them).

Needs: viewer.

**`scripts.list`**: Scripts: list the saved ones. The saved animation scripts of this model: their names and sizes.

- No parameters.

Needs: viewer.

**`scripts.rename`**: Script: rename. Renames a saved script. A name that is already taken is refused.

- `name` (string, required): The name of the saved script (scripts.list gives them).
- `to` (string, required): The new name.

Needs: viewer.

**`scripts.save`**: Script: save. Saves a script under a name, replacing a saved script of that name. The script is not run. Up to 100 scripts of 200000 characters.

- `name` (string, required): The name of the saved script (scripts.list gives them).
- `text` (string, required): The script text.

Needs: viewer.

### Selection

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `select.all` | view | yes | palette, cli, mcp, script |
| `select.clear` | view | yes | palette, cli, mcp, script |
| `select.invert` | view | yes | palette, cli, mcp, script |
| `select.sameClass` | view | yes | palette, cli, mcp, script |
| `select.where` | view | yes | palette, cli, mcp, script |

**`select.all`**: Select all visible. Selects every element you have not hidden.

- No parameters.

Needs: model.

**`select.clear`**: Clear selection. 

- No parameters.

Needs nothing but itself.

**`select.invert`**: Invert selection. 

- No parameters.

Needs: model.

**`select.sameClass`**: Select all of the same class. 

- No parameters.

Needs: model, selection.

**`select.where`**: Select where.... Select the elements that match a criteria text such as class = 'IfcWall' AND storey = 'EG'.

- `criteria` (string, criteria, required): Criteria text of the query language (a SQL WHERE subset).
- `mode` (string, `replace` / `add` / `remove`, default `"replace"`): replace the selection, add to it, or remove from it.

Needs: model.

### Sets

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `sets.apply` | view | no | palette, mcp, script |
| `sets.list` | read | no | palette, mcp, script |
| `sets.save` | write | no | palette, mcp |

**`sets.apply`**: Sets: select a set. Selects the members of a saved set (replace, add to or remove from the selection).

- `name` (string, required): Name of the set.
- `mode` (string, `replace` / `add` / `remove`, default `"replace"`): replace the selection, add to it, or remove from it.

Needs: viewer, model.

**`sets.list`**: Sets: list. The selection sets of the open model with their member counts and criteria.

- No parameters.

Needs: viewer, model.

**`sets.save`**: Sets: save the selection (or criteria) as a set. Saves the current selection as a named set, or, with criteria, a criteria set whose members follow the query.

- `name` (string, required): Name of the set.
- `criteria` (string, criteria, optional): Criteria text; a criteria set when given, else the selection is saved.
- `from` (array, optional): The elements of the set, by GlobalId (in a script: `from = failures of check "Rule"`); the elements in the model are saved. Else the selection is saved.

Needs: viewer, model.

### Settings

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `config.load` | destructive | no | palette, mcp |
| `config.reset` | destructive | no | palette |
| `config.restore` | destructive | no | palette, mcp |
| `config.save` | export | yes | palette, cli, mcp, script |
| `settings.describe` | read | no | palette, cli, mcp, script |
| `settings.export` | export | no | palette, cli, mcp |
| `settings.get` | read | no | palette, cli, mcp, script |
| `settings.import` | write | no | palette, cli, mcp |
| `settings.list` | read | no | palette, cli, mcp, script |
| `settings.reset` | write | no | palette, cli, mcp |
| `settings.set` | write | no | palette, cli, mcp |

**`config.load`**: Configuration: load.... Load a configuration file, several files or a folder, and apply it. Without a file the picker opens (several files at once). Replaces the settings the file holds; the undo stack does not bring them back.

- `file` (object, a file, optional): One configuration file (.json, .yaml). The picker opens when absent.

Needs: viewer.

**`config.reset`**: Configuration: reset to defaults. Put the configuration settings back to the defaults.

- No parameters.

Needs: viewer.

**`config.restore`**: Configuration: restore the last loaded. Load again the configuration last loaded in this browser

- No parameters.

Needs: viewer.

**`config.save`**: Configuration: save.... Saves the settings as a configuration file, JSON or YAML. In the viewer, without parameters, the save dialog opens; with parameters the file is a download. On the command line it writes the default configuration (no viewer settings are there), as xray-config.xray.yaml or .json under --out.

- `format` (string, `yaml` / `json`, optional): File format; yaml when absent. In the viewer the dialog opens when no parameter is given.
- `inline` (boolean, optional): As one file: every reference and parent is inlined.
- `sections` (array, optional): Only these sections (identity, classify, review, fourd, cleanup, viewer); all when absent.
- `name` (string, optional): Name written in the meta block of the file.
- `description` (string, optional): Description written in the meta block of the file.

Needs nothing but itself.

**`settings.describe`**: Settings: describe one. What a setting is: its type and range, default, help, scope, old names and current value.

- `path` (string, required): The setting path, such as view.sightlines.alphaMax. An old name of it works too.

Needs: viewer.

**`settings.export`**: Settings: export a file. Writes xray-settings.json: the settings that differ from their defaults, by canonical path. It holds no key, token or secret.

- `prefix` (string, optional): Only the settings under this group. All when absent.

Needs: viewer.

**`settings.get`**: Settings: read one. The current value of one setting, by its canonical path (or an old name of it).

- `path` (string, required): The setting path, such as view.sightlines.alphaMax. An old name of it works too.

Needs: viewer.

**`settings.import`**: Settings: import a file. Applies an xray-settings/1 document: a file, or the document itself. Each setting that cannot be applied is listed; the rest apply.

- `file` (object, a file, optional): An xray-settings.json file.
- `document` (object, optional): The document itself: { schema: "xray-settings/1", settings: { path: value } }.
- `persist` (boolean, default `true`): Keep the value in this browser where the setting is stored there. Off: only for this session where that is possible.

Needs: viewer.

**`settings.list`**: Settings: list. The settings under a path prefix (all when absent) with their current value, default and type.

- `prefix` (string, optional): A group such as view.sightlines. All settings when absent.
- `changed` (boolean, default `false`): Only the settings that differ from their default.

Needs: viewer.

**`settings.reset`**: Settings: reset to default. Puts one setting, or every setting under a prefix, back to its default.

- `path` (string, required): A setting path, or a group such as view.sightlines.
- `persist` (boolean, default `true`): Keep the value in this browser where the setting is stored there. Off: only for this session where that is possible.

Needs: viewer.

**`settings.set`**: Settings: set one. Changes one setting. The viewer updates as if you had used the control. A wrong path says which paths are close.

- `path` (string, required): The setting path, such as view.sightlines.alphaMax. An old name of it works too.
- `value` (any, required): The new value: a number, yes or no, text, a list or a map, as the setting asks.
- `persist` (boolean, default `true`): Keep the value in this browser where the setting is stored there. Off: only for this session where that is possible.

Needs: viewer.

### Tools

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `clash.raiseIssues` | write | no | palette, mcp |
| `classify.all` | write | yes | palette, cli, mcp |
| `classify.colour` | view | no | palette, mcp, script |
| `classify.decisions.export` | export | no | palette, mcp, script |
| `classify.epdImport` | write | no | palette, mcp |
| `classify.epdLink` | write | no | palette, mcp |
| `classify.epdList` | read | no | palette, mcp, script |
| `classify.export` | export | yes | palette, cli, mcp, script |
| `classify.override.clear` | write | no | palette, mcp |
| `classify.override.set` | write | no | palette, mcp |
| `classify.review` | view | yes | palette, cli, mcp, script |
| `classify.run` | write | yes | palette, cli, mcp |
| `classify.selection` | write | yes | palette, cli, mcp |
| `classify.stop` | view | no | palette, mcp, script |
| `clearance.toggle` | view | no | palette, mcp, script |
| `identity.export` | export | no | palette, mcp, script |
| `identity.import` | write | no | palette, mcp |
| `measure.clear` | view | no | palette, cli, mcp, script |
| `measure.distance` | read | yes | palette, cli, mcp, script |
| `penetrations.analyse` | view | no | palette, mcp, script |
| `penetrations.export` | export | no | palette, mcp, script |
| `penetrations.raiseIssues` | write | no | palette, mcp |
| `penetrations.run` | view | no | palette, mcp, script |
| `revision.compare` | write | yes | palette, cli, mcp |
| `revision.diff` | read | yes | script, cli, mcp |
| `revision.report` | export | yes | palette, cli, mcp, script |
| `revision.walk` | write | no | palette, mcp |

**`clash.raiseIssues`**: Clashes: raise issues. Makes an issue for each new result of a clash check (penetration or clearance) with a camera on the pair, a pin and a sketch; results already raised are skipped, and issues of results the latest run no longer reports are flagged. The check has to have run (penetrations.run).

- `check` (string, `penetration` / `clearance`, default `"penetration"`): Which check to raise from.
- `limit` (integer, 1..5000, optional): Raise only this many of the new results, the worst first. More than 200 new results need a limit (or confirmation by giving one).
- `dryRun` (boolean, default `false`): Only count the new, already raised and resolved results.

Needs: viewer, model, issues, geometry.

**`classify.all`**: Classify: all elements. Classifies all elements by discipline. In the viewer it runs the classifier of the panel; on the command line it uses the rules only (no decision model, no network).

- No parameters.

Needs: model.

**`classify.colour`**: Classify: colour by discipline. Colours the elements by their discipline, or puts the colours back.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer, model.

**`classify.decisions.export`**: Classify: export decisions (.xrd.json). Saves the decisions made on the open review package as a decisions file. Viewer only: the decisions are the ones made in this browser, so there are none on the command line. The reviewer name is left out.

- No parameters.

Needs: viewer.

**`classify.epdImport`**: Classify: import EPD library…. Reads EPDs from a JSON file (an export of the library, or a list) or a CSV file (columns Id, Programme, Name, Url, DeclaredUnit, GwpA1A3, ValidUntil, Note) into the library of the model. An EPD with the same id is replaced. The file is read from disk; nothing is fetched from a registry.

- `file` (object, a file, required): The .json or .csv file.

Needs: viewer, model.

**`classify.epdLink`**: Classify: link an EPD. Links an EPD of the library: to a Material facet code (all elements of that material share it), to the selected elements as a named set, or to the selected elements one by one (per-element override). An empty "epd" removes the link. The order of precedence is element, then set, then material.

- `level` (string, `material` / `set` / `element`, required): Where to link.
- `epd` (string, optional): The id of the EPD in the library. Empty removes the link.
- `material` (string, optional): With level material: the Material facet code, for example CONCRETE. Defaults to the material of the first selected element.
- `name` (string, optional): With level set: the name of the set.

Needs: viewer, model.

**`classify.epdList`**: Classify: list EPDs and links. Lists the EPD library of the model (id, programme, name, URL, declared unit, GWP A1-A3, valid until, note) and the links: by Material facet code, by set and per element (counts). Reads only; nothing is looked up on the network.

- No parameters.

Needs: viewer, model.

**`classify.export`**: Classify: export results. Classifies by rules and writes the results as classification.csv or classification.json (the viewer exports the results it holds).

- `format` (string, `csv` / `json`, default `"csv"`): File format.
- `scope` (string, `all` / `selection`, default `"all"`): All elements, or the selection.

Needs: model.

**`classify.override.clear`**: Classify: remove the hand-made result. Removes the manual result of elements. The element has no result until it is classified again.

- `elements` (array, optional): The elements (GlobalIds). The selection when absent.

Needs: viewer, model.

**`classify.override.set`**: Classify: set by hand. Sets the discipline, sub-discipline and division of elements by hand. The result has source manual, wins over every run and is kept with the model. The codes are checked against the schema.

- `elements` (array, optional): The elements (GlobalIds). The selection when absent.
- `discipline` (string, required): The discipline code of the schema.
- `subDiscipline` (string, optional): The sub-discipline code. Cleared when empty; kept when absent and the discipline is the same.
- `division` (string, optional): The division (MasterFormat) code. Cleared when empty; kept when absent.

Needs: viewer, model.

**`classify.review`**: Classify: select elements that need review. Selects every element whose classification needs review (a low confidence, a small margin or a failed check). In the viewer it uses the results the panel holds; on the command line it classifies by the rules first and the selection lives for the run.

- No parameters.

Needs: model.

**`classify.run`**: Classify by rules. Classifies the elements by discipline with the rules only (no decision model, no network) and counts the results. In the viewer it runs the classifier of the panel on the selection or all elements.

- `scope` (string, `all` / `selection`, default `"all"`): All elements, or the selection.

Needs: model.

**`classify.selection`**: Classify: selection. Classifies the selected elements by discipline. In the viewer it runs the classifier of the panel; on the command line it uses the rules only (no decision model, no network) on the --select elements.

- No parameters.

Needs: model.

**`classify.stop`**: Classify: stop. Stops the classification that runs, after the requests in flight.

- No parameters.

Needs: viewer.

**`clearance.toggle`**: Clearance: toggle colouring. Switches the clearance colouring (context elements by distance to the focus: clash, tight, ok) on or off.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer.

**`identity.export`**: Concrete: export for rebar mapping…. Writes the IFC with element ids and the concrete sets, and the sidecar manifest, for the rebar tool. Without parameters the export dialog opens and shows the pre-export checks. Viewer only: the ids come from the geometry and the IFC is written in the browser.

- `confirmFindings` (boolean, optional): Export now. True also confirms the pre-export findings that need it; false refuses when there are some. The dialog opens when absent.

Needs: viewer, model.

**`identity.import`**: Concrete: import rebar mapping…. Reads the rebar details that came back (a CSV with the columns Uid, DetailRef and ExportId) and shows the coverage; the status is kept per element. Without a file the import dialog opens, which also reads a returned IFC.

- `file` (object, a file, optional): The CSV that came back. The dialog opens when absent.
- `manifest` (object, a file, optional): The manifest (.xray-concrete.json) of the export; the last export of this session when absent.

Needs: viewer, model.

**`measure.clear`**: Measure: clear measurements. 

- No parameters.

Needs: viewer.

**`measure.distance`**: Measure: distance between two elements. The distance between two elements by GlobalId, from their bounding boxes: the gap (0 when they touch or overlap), the distance of the centres and its parts, in metres.

- `a` (string, globalId, required): GlobalId of the first element.
- `b` (string, globalId, required): GlobalId of the second element.

Needs: model.

**`penetrations.analyse`**: Penetrations: analyse. Runs the penetration analysis again with the scope and marker settings of the panel (or the ones you give) and fills the panel. Needs the geometry of the model, so it does not run headless.

- `scope` (string, `focus classes` / `focus only`, optional): Which elements to test as passing through; the setting of the panel when absent.
- `markers` (boolean, optional): Draw the markers; the setting of the panel when absent.

Needs: viewer, model, geometry.

**`penetrations.export`**: Penetrations: export the report as CSV. Runs the check when it has not run and downloads the rows as CSV.

- No parameters.

Needs: viewer, model, geometry.

**`penetrations.raiseIssues`**: Penetrations: raise issues. Makes an issue for each new penetration the latest run found (the Raise issues from results button). The same as clash.raiseIssues with check penetration.

- `limit` (integer, 1..5000, optional): Raise only this many of the new results, the worst first. More than 200 new results need a limit (or confirmation by giving one).
- `dryRun` (boolean, default `false`): Only count the new, already raised and resolved results.

Needs: viewer, model, issues, geometry.

**`penetrations.run`**: Penetrations: run the check. Finds where pipes, ducts and cables pass through walls, slabs and beams, and whether there is an opening. Needs the geometry of the model, so it does not run headless.

- `scope` (string, `focus classes` / `focus only`, default `"focus classes"`): Which elements to test as passing through.
- `markers` (boolean, default `true`): Draw the markers.

Needs: viewer, model, geometry.

**`revision.compare`**: Revision: compare with an earlier model…. Compares this model with an earlier one. In the viewer, without a file, the banner asks for a stored earlier model or an IFC file and opens the review walk. On the command line it compares by GlobalId with the earlier IFC file and returns the counts and the changed elements: new, deleted, changed (class, type, name, storey, material, properties, systems). The command line does not compare the geometry, so a moved or reshaped element is not seen, and an element whose GlobalId changed counts as deleted and new.

- `earlier` (object, a file, optional): The earlier model, an IFC file (.ifc or .ifczip). On the command line: --param earlier=path/to/earlier.ifc. In the viewer the picker opens when it is absent.

Needs: model.

**`revision.diff`**: Revision: what changed since an earlier model. Compares this model with an earlier IFC file and returns what changed: new, deleted and changed elements with the kinds of change, in memory only. Nothing is stored: no snapshot, no review session, nothing in the ledger, and the screen stays as it is. In the viewer the geometry is compared too (a moved or reshaped element is seen); on the command line only GlobalIds and attributes are. revision.compare is the one that opens the review walk.

- `earlier` (object, a file, optional): The earlier model, an IFC file (.ifc or .ifczip). On the command line: --param earlier=path/to/earlier.ifc. In the viewer the picker opens when it is absent.

Needs: model.

**`revision.report`**: Revision: export the report. Save the revision report (a CSV and a summary) for the open walk. On the command line, with the earlier IFC file, it writes the report of the comparison of revision.compare, with every change undecided.

- `earlier` (object, a file, optional): The earlier model, an IFC file. Required on the command line; the viewer reports on its open walk.

Needs: model.

**`revision.walk`**: Revision: review changes (walk). Open the revision walk: confirm what changed between an earlier model and this one. It opens the walk that is open, resumes the stored one, starts the one the banner offers, or asks for an earlier model (revision.compare).

- No parameters.

Needs: viewer, model.

### Views

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `camera.angles` | view | no | palette, mcp, script |
| `camera.get` | read | no | palette, mcp, script |
| `camera.named` | view | no | palette, mcp, script |
| `flythrough.add` | write | no | palette, mcp |
| `shot.delete` | destructive | no | palette, mcp |
| `shot.describe` | read | yes | palette, mcp, script, cli |
| `shot.duplicate` | write | no | palette, mcp |
| `shot.export` | export | no | palette, mcp, script |
| `shot.get` | read | no | palette, mcp, script |
| `shot.go` | view | no | palette, mcp, script |
| `shot.import` | write | no | palette, mcp |
| `shot.link` | read | no | palette, mcp, script |
| `shot.list` | read | no | palette, mcp, script |
| `shot.move` | write | no | palette, mcp |
| `shot.rename` | write | no | palette, mcp |
| `shot.save` | write | no | palette, mcp |
| `shot.set` | write | no | palette, mcp |
| `shot.update` | write | no | palette, mcp |
| `view.frame` | view | no | palette, mcp, script |
| `view.frameAll` | view | no | palette, cli, mcp, script |
| `view.frameSelection` | view | no | palette, cli, mcp, script |
| `view.projection` | view | no | palette, cli, mcp, script |
| `views.go` | view | no | palette, mcp, script |
| `views.list` | read | no | palette, mcp, script |
| `views.next` | view | no | palette, mcp, script |
| `views.play` | view | no | palette, mcp, script |
| `views.prev` | view | no | palette, mcp, script |
| `views.save` | write | no | palette, mcp |

**`camera.angles`**: Camera: set angles. Sets any of azimuth, elevation, distance, roll, field of view or lens of the live camera; the rest stays. The camera turns about its target. Azimuth 0 looks north, 90 east; elevation is the height above the target level.

- `azimuth` (number, deg, optional): Compass bearing the camera looks towards: 0 north, 90 east, 180 south, -90 west. Wraps.
- `elevation` (number, deg, -90..90, optional): Angle above the level of the target: 0 level, 90 straight above.
- `distance` (number, m, 0.01..1000000, optional): Metres from the camera to its target.
- `roll` (number, deg, optional): Turns the picture about the line of sight, clockwise when positive.
- `fov` (number, deg, 1..170, optional): Vertical field of view in degrees.
- `lens` (number, mm, 4..2000, optional): Focal length in millimetres, 35 mm equivalent. Instead of fov.
- `over` (number, s, 0..600, optional): Seconds the camera takes to get there; 0 jumps. The navigation move time when absent.
- `north` (string, `project` / `true`, default `"project"`): Which north the azimuth counts from: the model's own (project) or true north from the map alignment.
- `trueNorth` (number, deg, -360..360, optional): With north true: the bearing of the model north from true north. The map alignment gives it when absent.

Needs: viewer.

**`camera.get`**: Camera: read angles. The live camera: position, target, field of view, lens, and the angles azimuth, elevation, roll and distance. Azimuth 0 looks north, 90 east; elevation 90 looks straight down.

- `north` (string, `project` / `true`, default `"project"`): Which north the azimuth counts from: the model's own (project) or true north from the map alignment.
- `trueNorth` (number, deg, -360..360, optional): With north true: the bearing of the model north from true north. The map alignment gives it when absent.

Needs: viewer.

**`camera.named`**: Camera: named view. Turns the camera to top, bottom, front, back, left, right or iso (iso ne, iso nw, iso se, iso sw), as the view cube does. With fit the box of the selection or of the model fills the picture.

- `name` (string, `top` / `bottom` / `front` / `back` / `left` / `right` / `iso` / `iso ne` / `iso nw` / `iso se` / `iso sw`, required): The view.
- `fit` (string, `none` / `selection` / `model`, default `"none"`): none keeps the target and distance; selection or model fits that box.
- `over` (number, s, 0..600, optional): Seconds the camera takes to get there; 0 jumps. The navigation move time when absent.

Needs: viewer.

**`flythrough.add`**: Add fly-through keyframe. Add the current view as a keyframe at the end of the active fly-through.

- `name` (string, optional): Name of the keyframe; the next free "Keyframe n" when empty.

Needs: viewer, model.

**`shot.delete`**: Shot: delete. Deletes a shot. Its drawings stay with the Drawings list.

- `shot` (string, required): The shot: its name, its id or its 1-based position in the list.

Needs: viewer, model.

**`shot.describe`**: Shots: describe the fields. Every field a shot has: its path, type, default, unit and help. With a shot, also its value. This is the registry the edit dialog and shot.set use.

- `shot` (string, optional): A shot to read the values of; none gives the types only.
- `group` (string, optional): Only one group: Name, Camera, Caption, Output, Content or View settings.

Needs nothing but itself.

**`shot.duplicate`**: Shot: duplicate. Copies a shot, without its drawings, to the place after it.

- `shot` (string, required): The shot: its name, its id or its 1-based position in the list.

Needs: viewer, model.

**`shot.export`**: Shots: export a file. Writes every shot of the model as a views file that shot.import and the Views tab read.

- `thumbnails` (boolean, default `true`): Keep the small pictures. Off makes a smaller file.

Needs: viewer, model.

**`shot.get`**: Shot: read fields. The fields of a shot by path (camera.position, camera.azimuth, caption.title, output.width ...) and its camera angles. Without paths: all fields.

- `shot` (string, required): The shot: its name, its id or its 1-based position in the list.
- `paths` (array, optional): The field paths to read; the own fields of the shot and the view settings it sets when absent.
- `north` (string, `project` / `true`, default `"project"`): Which north the azimuth counts from: the model's own (project) or true north from the map alignment.
- `trueNorth` (number, deg, -360..360, optional): With north true: the bearing of the model north from true north. The map alignment gives it when absent.

Needs: viewer, model.

**`shot.go`**: Go to a shot. Restores a shot: the camera, cuts, modes, selection and hides. The camera flies there over the time given.

- `shot` (string, required): The shot: its name, its id or its 1-based position in the list.
- `over` (number, s, 0..600, optional): Seconds the camera takes to get there; 0 jumps. The navigation move time when absent.
- `animate` (boolean, default `true`): Fly there (true) or jump (false).

Needs: viewer.

**`shot.import`**: Shots: import a file. Adds the shots of a views file to this model. A shot with the same id is replaced. The file picker opens in the viewer when no file is given.

- `file` (object, a file, optional): The .json file from shot.export or the Views tab. The file picker opens in the viewer when neither file nor document is given.
- `document` (object, optional): The document itself, as the export gives it, instead of a file.

Needs: viewer, model.

**`shot.link`**: Shot: share link. The link that opens this model on a shot, to copy into a message. The camera and the settings are in the link, not the model.

- `shot` (string, required): The shot: its name, its id or its 1-based position in the list.

Needs: viewer, model.

**`shot.list`**: Shots: list. The shots of this model in order, with their tags, caption and 4D date. A shot is a saved view.

- `tag` (string, optional): Only the shots with this tag.

Needs: viewer, model.

**`shot.move`**: Shot: move in the list. Moves a shot to a position of the list (1 is the first).

- `shot` (string, required): The shot: its name, its id or its 1-based position in the list.
- `to` (integer, 1..10000, required): The new position, 1-based.

Needs: viewer, model.

**`shot.rename`**: Shot: rename. Renames a shot. A name that is taken gets a number.

- `shot` (string, required): The shot: its name, its id or its 1-based position in the list.
- `name` (string, required): The new name.

Needs: viewer, model.

**`shot.save`**: Shot: save. Saves the current view as a shot with a name, and sets any fields you give (caption.title, tags, output.width ...).

- `name` (string, optional): The name; the next free "View N" when empty.
- `fields` (object, optional): Field path to value, for example {"caption.title": "Plant room", "tags": "plan, report"}.

Needs: viewer, model.

**`shot.set`**: Shot: set fields. Sets one field of a shot by path (path and value) or several (fields). The value is checked against the field; null clears an optional one. The angle fields move the camera about its target.

- `shot` (string, required): The shot: its name, its id or its 1-based position in the list.
- `path` (string, optional): The field path, for example camera.azimuth. shot.describe lists them.
- `value` (any, optional): The value: a number, text, yes or no, or a list. Text such as "35 mm" is read.
- `fields` (object, optional): Several fields at once: path to value.
- `north` (string, `project` / `true`, default `"project"`): Which north the azimuth counts from: the model's own (project) or true north from the map alignment.
- `trueNorth` (number, deg, -360..360, optional): With north true: the bearing of the model north from true north. The map alignment gives it when absent.

Needs: viewer, model.

**`shot.update`**: Shot: update from the view. Takes the current view into a shot again: the camera, cuts, modes, selection and hides. The name, caption and drawings stay.

- `shot` (string, required): The shot: its name, its id or its 1-based position in the list.

Needs: viewer, model.

**`view.frame`**: Frame selection (or all). Fly to the selection. With nothing selected, frame the whole model.

- No parameters.

Needs: viewer, model.

**`view.frameAll`**: Frame all. 

- No parameters.

Needs: viewer, model.

**`view.frameSelection`**: Frame selection. 

- No parameters.

Needs: viewer, model.

**`view.projection`**: Toggle perspective / orthographic. Orthographic is an approximation: a 2 degree field of view with the camera moved back.

- No parameters.

Needs: viewer, model.

**`views.go`**: Go to a saved view. Restores a saved view by name or 1-based position.

- `view` (string, required): Name or position of the view.
- `animate` (boolean, default `true`): Fly there (true) or jump.

Needs: viewer.

**`views.list`**: Saved views: list. The names of the saved views, in order.

- No parameters.

Needs: viewer.

**`views.next`**: Next saved view. 

- No parameters.

Needs: viewer.

**`views.play`**: Play saved views. Plays the saved views one after the other, or stops them when they play. With state on it only starts, with off it only stops.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.
- `dwellMs` (integer, ms, 500..60000, optional): How long each view stays; the last setting when absent.

Needs: viewer.

**`views.prev`**: Previous saved view. 

- No parameters.

Needs: viewer.

**`views.save`**: Save view. Save the camera, cuts, modes, selection and hides as a named view.

- `name` (string, optional): Name of the view; the next free "View N" when empty.

Needs: viewer, model.

### Visibility

| Operator | Effect | Without the viewer | Offered in |
| --- | --- | --- | --- |
| `visibility.hide` | view | no | palette, cli, mcp, script |
| `visibility.isolate` | view | no | palette, cli, mcp, script |
| `visibility.unhideAll` | view | no | palette, cli, mcp, script |
| `xray.toggle` | view | no | palette, mcp, script |

**`visibility.hide`**: Hide selected. 

- No parameters.

Needs: viewer, model, selection.

**`visibility.isolate`**: Hide everything not selected. 

- No parameters.

Needs: viewer, model, selection.

**`visibility.unhideAll`**: Unhide all. Clears the elements you hid. Pins stay.

- No parameters.

Needs: viewer, model.

**`xray.toggle`**: Toggle x-ray. Switches the x-ray look (ghosts for what is in the way of the focus) on or off.

- `state` (string, `on` / `off` / `toggle`, default `"toggle"`): on, off or toggle.

Needs: viewer.

<!-- operators:end -->

## See also

Chapter 32 (the 4D command line), chapter 33 (the agent skill), chapter 35 (scripting hooks), chapter 18c (the ledger).
