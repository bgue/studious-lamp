# Changelog

What changed in the X-ray viewer, newest first. One section per release; the number is the viewer download number
(`tools/viewer-release.txt`). The viewer shows the newest section once, the first time you open a new version.

## Unreleased

## v69 - 2026-12-28

- The phone test no longer reports "no compass while walking" when nobody walked.
- **Plain words in the field.** The pages for crews say what to do, not how they work: gone are the notes about memory, storage and network, the source of the model's location, the numbers of the drawing, and "kept only in this page on this device". The dialog says **to send to the office** and not a server name. "Reset calibration" is now **Undo the correction**. The phone test shows works, partly or problem, with the rest under **Details**.
- **Pages opened inside an app no longer say "Done" when no file was saved.** A test on a real iPhone showed that the preview of an app gives a page no location or compass, and that a saved file arrives nowhere. The live page now notices this, asks if the file is there before it counts the marks as sent, and offers **Copy as text**. A page that an app shows without running it says that its buttons do not work. The phone test says when it runs inside an app.

## v68 - 2026-12-25

- **A direction funnel on the You are here dot.** On the live map page a funnel opens from the dot the way you face (or the way you walk, without a compass). Turn until it is on the red line to the issue: it goes green, and the panel says **In the funnel: ahead of you**. It is wider when the compass is less sure. This replaces the turn hint ("Turn 40° left"). The distance now reads **13.2 m SE**. The compass is also right when the phone is held sideways, and steadier.
- **Test the phones of your crew.** `xray phone-test --out phone-test.html` writes one page to open on a phone the way your crew opens its pages: from Files, mail or a chat app. It shows whether the phone keeps marks, takes a photo and a selfie, reads the compass and GPS, hands over a file and, with `--to`, reaches your server. It records a walk with its line, distance, moving time and speed. It guides you back to a spot you marked with a distance and direction such as **13.2 m SE** and an arrow, and says how far off GPS was. The report it makes has no position in it.

## v67 - 2026-12-24

- **What a plan saves.** **Plan who does what** holds its plan against the nominal way of working: people get up to 2 issues at a time at the site office and come back for the next, with 30 minutes for each trip. A small table shows the jobs done, how often people are sent out and the time on the way, for the same people and hours. Both numbers can be changed under **Times**. On the command line `xray dispatch check` shows it, with `--at-a-time` and `--trip`.
- **The last mark is kept too.** In v66 a page that was closed in the same moment as the last mark could still lose that one mark (6 of 120 in our test on a busy computer, none of 180 now). Earlier marks were safe. Make pages again to get this.

## v66 - 2026-12-24

- **What the crews report feeds the next plan.** **Plan who does what** has **Read updates...**: done work leaves the plan, not done stays in it, and constrained work and open questions wait. The waiting ones are listed with the reason and the note; tick what can go on and it is planned again. On the command line: `xray dispatch export --reported updates.json --go-on 12,15`.
- **Marks on a page are kept twice.** A page opened from a file could lose its marks when it was opened again, because the browser does not always keep them (we measured this in Chromium). Marks, site progress and updates waiting to be sent now have a second copy, and the newer one is used. Pages made before this release do not have it: make them again.
- An issue with an open question from site is no longer planned until somebody lets it go on.

## v65 - 2026-12-23

- **Choose the word for an issue type.** The setting `issues.typeWords` changes the word people see: `{"Work order": "Task"}` shows Task everywhere, and `{"Work order": ""}` shows plain Issue. It covers the lists, filters, menus, maps, field pages, PDF sheets and CSV files. Stored issues, BCF files and imports keep their type, and filters accept either word. Set it in Settings, in a configuration file, in the site's `xray.config.json`, or with `--config` on the command line.
- **Plan who does what.** A new command in the Issues menu shares the issues out over people or zones, puts each walk in order, and makes one page for each walk. Four short steps say who does which kind of issue, how many people, the standard times and what counts; then **Quick plan** shows the plans on the plan of the building. A stronger solver can be used through two files. The same from the command line: `xray dispatch export`, `solve`, `check` and `pages`. Manual chapter 15.4c.
- **Pages that send their updates to the office (optional, off by default).** `xray responses add` gives exported pages the address of your own server, `xray serve`. The person on site marks issues, signs with initials and maybe a selfie, and presses **Send**. Without a signal the updates wait on the phone. `xray responses apply` turns what came in into a file the viewer reads. A page that was not given an address cannot send. Not yet tested on real phones.
- **Walks are measured along the grid of the building.** The walking order of a dispatch page now counts the distance along the two grid directions instead of the straight line, and a change of level counts as 30 m. Some lists change their order.

## v64 - 2026-12-23

- **Constrained, with a reason.** On a field page an issue can be marked **Done**, **Not done**, **Constrained** or **Question**. Constrained asks why: access, material, equipment, labour, earlier work not finished, design or information, permit, safety, weather or other. It replaces "Cannot reach" and "Blocked". The issue stays open, and the office gets the reason as the property `Constraint.Reason`, to filter and count.
- **One set of answers for both ways back.** The updates file is now `xray-issue-updates/2`; files of older pages are still read. The shared `.bcfzip` carries the same answers and reasons. The tables for source systems have a new last column, `reason`.
- **Open in the source system.** An issue that has a record link shows it on the front of its card, such as **Open in Sample RFI log**. It was hidden under Details.
- **The walking line is fainter and shows the way.** Arrowheads point to the next stop, and the dots drift slowly in that direction. A device set to reduce motion shows the line still.
- A new page no longer picks up marks that an older page of the same name left on the phone, and a mark sent late never replaces a newer one.

## v63 - 2026-12-23

- **Priority 1 first on field pages.** Export for the field has a new choice, on by default: the open priority 1 issues (1, P1, immediate, critical, urgent) are listed first as **Do now** with large pins, and every other issue is **If time**: by priority, and the shortest walk within each priority. The card of an issue says which it is. Scripts: `issues.exportField priorityFirst`, and `issues.overhead dispatchAll` with `dispatch`.
- **Work times are no longer shown on issue maps.** The estimates and the clock still decide what fits a time budget, and they stay in the data block of the page with where they come from. The Work column, the times in the Walk column and the Time line are gone.
- **Every pane of a field page can be resized, and the side columns fold.** Drag the dividers beside the list and the issue; their chevrons fold a column away and bring it back. On a phone, drag the grip of the list or the card to the height you want. The page remembers the sizes.
- **The sidebars of the viewer can be resized.** Drag the inner edge of the left or right sidebar; a double click gives the usual width back.

## v62 - 2026-12-22

- **One button on the 3D picture of a field page.** The level names, Cut - and Cut +, Top, Reset, See through and its Fade slider are now behind a single **⋯** button, so nothing else covers the model. The panel stays open while you adjust the cut or the fade, and closes on a tap outside, **⋯** or Esc.
- **Fixes on field pages.** In the 3D picture, pins above the cut or behind the camera are hidden; before, they stayed where they were or piled up in the top left corner. The issue list shows numbers of two and three digits in full.
## v61 - 2026-12-22

- **Dispatch sheets show a walking route and the time it takes.** The "if time" issues are now ordered as a walk from the task (Stop 1, 2, 3, a dashed line on the plan; straight-line distances, not paths around walls), with a clock per stop ("Stop 3 · 4 m · +6 min · at 0:41") and totals for work and walking. Work time comes from the issue's own estimate (`estimate` in an import list, `issue.estimate` in a CSV, or `estimateFrom=Set.Name`) or else a pro forma default by type (RFI 10, Punch 20, Inspection 15, Work order 45, others 15 min; `proforma=Punch:30,*:20` overrides), and every time says which it is. `walkSpeed` (1.0 m/s) and `timeBudget` (minutes) mark the stops that do not fit. `dispatchOrder=distance` keeps the old order. The export dialog has Order and Time budget.
- **Crews can mark issues on the page and the office sends it back.** Pages made with `updates=true` (or the dialog's "Let crews mark issues done or blocked") have Done, Blocked, Needs info and a note in the issue panel; **Save updates** downloads an updates file, with no names in it and no network use. `xray run issues.importUpdates --param file=...` merges the files of several crews (latest wins, disagreements listed) and writes a CSV and JSON per source system, with `statusMap=done:Closed,...` and the record links; the viewer applies an updates file to its issues (drop it, or Import field updates…). On the live map page the older Update mode is off on such pages, so there is one way to report.
## v60 - 2026-12-22

- **Dispatch: one task, the rest if time.** `issues.overhead` and batch jobs take `dispatch` (a where filter such as `"Type = 'Fire damper'"`, pin numbers, or `ids:PP-005,PP-009`): those issues are the tasks, drawn large, and the other issues within `dispatchRadius` (15 m by default) on the same level are shown smaller as "If time", sorted by distance ("6 m from #12"); the rest are left off. `splitBy=task` makes one sheet per task for each person sent, and index.html counts tasks and if-time issues. In the viewer, the plan's export options have a Tasks box, the radius and task under Split by. The page data marks each issue's `role`.
- **Maps across several models.** `xray run` and `xray batch` with several IFC files make one map across them: levels at the same height with different names (`Erdgeschoss`, `00 groundfloor`) now draw the whole floor, each issue shows the model it is on (a Model column and `model` in the page data), `where model = "Building-Hvac.ifc"` picks issues by model, and file names read `<first>-and-2-more`.
- **`xray batch --watch`** runs the batch again each time the jobs file, an issue list or the model changes, keeping the model loaded; a failed run prints why and the watch goes on.
## v59 - 2026-12-20

- **Faster command-line runs.** `xray run` and `xray batch` no longer build smooth normals and render buffers they never use (the same pages, about 15% less time), and `--cache DIR` (or `XRAY_CACHE_DIR`) keeps the loaded model between runs: a second batch on the same 57 MB model takes 1.1 s instead of about 7 s. The cache is off unless asked; it holds the model's properties and geometry like the IFC, so keep it local.
- **The viewer's map export and the command line make the same pages.** The export dialog now hands its choices to `issues.overhead`, so a page from the viewer and one from `xray run` match. A split export comes as a pack with `issues-state.json`, and the dialog takes **Compare with an earlier export (issues-state.json)** to mark what is new and changed. A drawn area is now named by its corners (`area 0, 0 to 30, 25 m`). Up to 500 pictures per export.
- **Issue pages hold their data once.** The page's own scripts (panel, Nearby, GPS map, 3D pictures) now read the public `xray-issues` block, which gains `modified` and `area` (and `createdBy` and `modifiedBy`, only with people opted in). Pages are a little smaller with many issues.
## v58 - 2026-12-20

- **Fix: private properties of an imported list stayed off command-line pages only in the viewer.** Since v55, pages made on the command line from a JSON or CSV list (`xray run issues.overhead`, `xray batch`) showed properties the list marked `private` (and person-typed ones). They are now left out as in the viewer. Pages made with v55 to v57 from such lists may hold them; make them again before sending them on. The changed-issue mark may fire once for those issues.
- **Issue pages carry their data for other apps.** Every issue page and SVG has a public block `xray-issues` (format `xray-issues-page/1`, schema in `public/schemas/`): each issue with its source and external id, numeric position, element GlobalIds, typed properties with units, links and its pictures; rows and pins carry `data-issue-key`. Only what the page shows is in it. `xray extract page.html --out dir/` writes `issues.json` and the pictures ([issue-pages-data.md](web/docs-features/issue-pages-data.md)).
- **What is new since the last pack.** `xray batch` writes `issues-state.json` with the pages; the next run with `--since <last pack>` marks new issues with a solid ring and changed ones with a dashed ring (a change is anything the crew would see on that page: status, fields, place, description, due date, properties, links), adds a Since column and a "New and changed only" checkbox, lists the issues no longer listed, and counts all three on index.html. Issues are matched by source and external id, so lists re-imported every week still match. `--changed-only` makes pages of the new and changed issues alone.
## v57 - 2026-12-19

- **`class IfcWall` takes its subtypes.** In scripts, `class IfcWall` now also means IfcWallStandardCase and IfcWallElementedCase, and an abstract class such as `class IfcBuildingElement` or `class IfcFlowTerminal` means all of its kinds (IFC2X3, IFC4 and IFC4X3). Only the subtypes the model has are added, so the query stays short. `where class = "IfcWall"` stays exact and warns when it misses a subtype.
- **Maps by grid lines.** `issues.overhead` and batch jobs take `grid`: `--param grid=C-E/2-4` maps the bays between axes C and E and 2 and 4, `grid=C-E` the whole length the other way, `grid="Main grid:C-E/2-4"` when the model has several grids. It works on top of a level and on split pages; a turned grid gives a turned area. It needs IfcGrid in the file (export grids from Revit).
## v56 - 2026-12-19

- **One import list can hold several systems.** A `xray-issue-import/2` file may declare `sources` (each with its own `recordUrl` and `complete`) and give each issue a `source`; a CSV with version 2 headers takes a `source` column. Each issue keeps its own source for dedupe, its default property set, its record link and not-in-source flagging. Sample: `fzk-mixed.json`.
- **A map of part of a level.** `issues.overhead` and batch jobs take `bbox` (`x0,y0,x1,y1` in IFC metres; in a job also four numbers) on top of the region: `--param region=level:Grade --param bbox=0,0,30,30` maps that corner of that level, and with `splitBy=level` each level page is cut to the area. With `near` the plan is where the two overlap.
- **One pipeline run takes lists from several systems.** `--issues` can be given once per list on `xray batch` and `xray run` (`--issues rfi.json --issues punch.json --issues workorders.csv`); each list keeps the source of its own file, so one run makes crew maps across RFI, punch and work-order exports. Only CSV and JSON lists combine. With `--json` the import report no longer goes to standard output, so the output parses as JSON.

## v55 - 2026-12-19

- **Issue import takes any properties and links.** The new format `xray-issue-import/2` (and CSV headers like `rfi.Cost impact [number EUR]`, `link.A-201 [document]`, `issue.Raised punch item`) brings typed, unit and private properties and hyperlinks onto each issue, from RFI, punch, work order or inspection exports. A record link is made from a template, links between issues select the target, links are listed in Properties and printed on field pages and PDFs, a complete list flags issues it no longer has, and `upstreamId` and `space` anchor an issue. `xray run issues.validateImport --param file=...` checks a file and lists its problems with row and JSON pointer. Version 1 files import as before. Three FZK-Haus sample lists show it.
- **A source tree shows the upstream model beside the IFC.** Drop a `*.tree.json` (an export of Revit or Navisworks) with the IFC or after it and the Model tab gets a third view, **Source tree**: the files, levels, categories, families, types and instances the model was made of, without the containers IFC invents. Click a node to select its elements; select an element in 3D and the tree opens to it. The header says how many nodes were found (`FZK.rvt: linked by Attr.Tag: 75 of 78 found in AC20-FZK-Haus.ifc`), and two groups list nodes that reached no element and elements no node reached. Search and sets work by the upstream id: `source.key = '367888'`, `source.key IN ('367888', '367890')`, `source.path LIKE 'Clinic.rvt/Level 1/Doors/%'`, `source.kind = 'instance' AND class = 'IfcDoor'` and `"source.Fire Rating" = 'EI 30'` in the search bar and in criteria sets; the node menu has **Save as search set**. Without the tree these say "needs the source tree: drop its .tree.json". Scripts get `node "path"`, `node key "367888"`, `the node of it`, `the nodes` and checks over nodes; `xray live`, `xray check` and `xray film` take `--tree FILE`. The tree is never saved into links, views, presets or packed pages. The setting `model.sourceTree.linkField` names the IFC field that holds the upstream id when it is not found ([source-tree.md](web/docs-features/source-tree.md)).
- **Scripts can check a model and report it.** A task can hold rules: `check "Doors are rated" for each door in class IfcDoor`, then `where` lines (the rule does not apply when false) and `expect` lines with an optional `else "reason"`, then `end check`. Each element gets pass, fail, warning (`as warning`), not checked (a value the viewer cannot know) or error (the others go on). The Script tab lists one line for each rule with its counts; a click on the rule selects the elements that failed and a click on the failed count tints them. `the results of check "..."`, `the checks` and `failures of check "..."` read the results in the script, and `run sets.save(name = "...", from = failures of check "...")` saves the failures as a set. `report.write` gives a CSV, JSON or BCF file (it asks first; the BCF names no person). On the command line, `xray check rules.xrayanim model.ifc --report out.csv` prints a line for each rule and exits 4 when something failed ([script-checks.md](web/docs-features/script-checks.md)).
- **A rule set runs on any model.** A property set the model does not have (`Qto_DoorBaseQuantities` on a file exported without base quantities) is a warning once in a task, and its properties read as empty; in a film it stays an error. In a `where` or `expect` line, an empty value against a number is not met, so a door with no width fails `expect ... >= 0.85 m`, with `(no value)` after the reason, instead of being an error. `xray check` exits 4 for errors in a rule that is not `as warning` too. A rule on `class IfcWall` warns when the model also has `IfcWallStandardCase` (or another `StandardCase` or `ElementedCase` subclass) that the list leaves out, with the count. Tried on five real models.
- **Fire ratings with a suffix compare by minutes.** `EI 30-C`, `EI 30CS`, `EI2 30-Sa`, `EI 60 S200` and `E 30 (o->i)` read as ratings in script comparisons. Before, they compared as text, where `EI 120` sorts below `EI 60`.
- **Scripts can name things of the model and ask about them.** `element "<GlobalId>"`, `storey "Level 2"`, `set "Fire doors"`, `system "Heating"`, `view "Entrance"`, `file "arch.ifc"`, `issue 12` and `the model` give objects you can keep in a name, compare, pass on and log (an object shows as its name; `=` against text still compares the text). Ask them facts, such as `the height of it in mm`, `the elevation of storey "Level 2"` or `the elements of system "Heating"`, and follow relations of an element: `the host of it` (the wall of a door), `the fillers of it` (the doors in a wall), `the openings`, `the parent`, `the parts`, `the connected` and `the systems of it`. They also go where elements go: `select the host of it`, `isolate (storey "Level 2")`, `repeat for each door in the fillers of it`. A name the model does not have is an error before the run, with the names it has ([animation-script.md](web/docs-features/animation-script.md)).
- **Areas and volumes in mm² and mm³ read correctly.** A file whose project area or volume unit has a prefix (a square millimetre, a cubic centimetre) had its area and volume properties 1 000 or 1 000 000 times too large: the prefix was applied once instead of squared or cubed. The browser reader and the converter both read them correctly now.
- **Every property of the IFC file, not only 24.** After a model with its IFC file opens, the viewer reads all property sets and quantities in the background (the status area shows progress). The Properties panel then lists every set, the model table, `where`, sets and search get them as columns, and scripts can read them. Values come in SI units and are not cut or rounded. Turn it off with **Read all properties** in the settings. Scripts have a third state for what the viewer cannot know: `if p is unknown then ...`; `is empty` is false for it.
- **Scripts can match patterns, use units and compare fire ratings.** `name of it matches "D-###"` tests a whole text against a simple pattern (`#` a digit, `@` a letter, `?` one character, `*` any run, `[A-C]` a set, `\#` the sign itself; `matches exactly` cares about case) with no regular expressions, so it is safe on a shared page. A number may carry a unit, `900 mm`, `2.1 m`, `90 cm`, `12 m2`, `0.5 m3`, `30 kg`, and is the SI number the viewer keeps, so `property "Qto_DoorBaseQuantities.Width" of it >= 900 mm` compares in metres; `x in mm` gives a number in that unit; mixing kinds such as `2 m > 3 m2` is an error before the run. Fire ratings written as text (`EI 60`, `REI 90`, `F60`, `60 min`, `1 h`) compare by minutes, and `REI 60 >= EI 60` is true while `E 60 >= EI 60` is false; `the minutes of "EI 60"` is 60. Distances, seconds and the other uses of `in` read as before ([animation-script.md](web/docs-features/animation-script.md)).
- **Scripts can catch their own errors, and checks are shorter to write.** `try`, `catch problem`, `end try` runs the first part and, when anything in it fails (a bad number, a list place that is not there, a refused operator even after `stop on error`), runs the `catch` part instead; the name and `the error` hold the message, code, line and, for an operator, its id. `throw "text"` raises an error of your own and `throw` alone inside a `catch` raises the caught one again. It works in tasks and in films, in handlers and functions, and nests. Syntax errors, the check before a run, the statement and time limits and Stop are not caught. Conditions now also read `is` and `is not` (like `=` and `<>`, so `if property "Pset_WallCommon.IsExternal" of it is true then` works), `is empty` (true for a missing property and an empty list, and no type error for a yes/no property), `is a number` and `is one of "A", "B", "C"`. `the count of elements where class = IfcDoor` and `the number of elements in class IfcDoor` count without a loop. `try`, `catch` and `throw` are now words of the language, so they cannot be used as names ([animation-script.md](web/docs-features/animation-script.md)).
- **Task loops can cover a whole model.** The check before a task ran used the film limit of 500 passes per loop, so `repeat for each element in class IfcWall` was refused on any model with more than 500 walls. The check (in the Script tab, `xray run-task`, `xray live` and before a run) now uses the task's own limit. The statement limit of a task (100 000) is the new setting `scripts.task.maxSteps` (1 000 to 10 000 000), and one loop may run as many passes. The messages name the setting.
- **`xray live` keeps names between lines.** `put 0 into n` on one line is there on the next, with lists and records as they were. `.vars` lists the names and `.reset` forgets them.
- **`xray live`: an interpreter for animation scripts.** `node web/tools/xray.mjs live model.ifc --out DIR` starts the viewer once, keeps the model loaded and gives you a prompt. You type script (blocks continue on a `...>` prompt), and each chunk runs against the viewer; stills from `export picture` are written to the folder as they are taken, so many plan, elevation and 3D pictures need no reload. It runs chunks as tasks (`run ... into` and `the result` work) or, with `.mode film`, as compiled films; handlers, functions, `use` and `param` lines stay between chunks. Dot commands load files, check, take a still, list and run operators, and run JavaScript in the page. Piped input works for CI, with exit code 2 for compile errors and 3 for a failed run ([xray-live.md](web/docs-features/xray-live.md)).

## v54 - 2026-12-14

- **The first view fits the part of the screen you can see.** On a phone the tool strip and the sidebar rails cover the edges of the 3D view, and the opening view (and Home) put part of the model under them. The model is now fitted into the uncovered area and centred there, and the first view is framed again once the page has finished laying out (unless you have already moved the camera).
- **A shorter main path in the studio.** The studio opens with about 40 controls instead of 62. The tool strip shows Open model, Section, Measure, Plan & split, Penetrations and Photo, and a **More tools** list (icon, name and key, in the groups Look, Check, Data and Other) for the other eleven; a tool that is on, such as x-ray switched off, stays on the strip. The right sidebar shows Properties and 4D, with a `⋯` menu for Classification, Parameters and Script. The section tools beside the view cube are one **Section** button until a section exists or you open them, and the roll and turn arrows show when the pointer is on the cube. The status bar keeps the model, the issues, the selection and the message; x-ray, the bucket counts and the frame time are in the `ⓘ` details. A selection that is too small to see in the current view gets a quiet hint with the frame key. Nothing was removed: every tool keeps its key, action and search row, and the new setting **Show all tools** (`ui.showAllTools`) gives back the whole layout.

## v53 - 2026-12-14

- **Real models: framing, plan and titles.** One distant stray element (a Revit origin marker 190 m from a school) no longer makes the building small: Home in the studio, the field page's plan rectangle, its area picture and poster fit the main body of the model, and the zoom range and far plane still reach the stray; a detached annex stays in. A cutaway plan of a model built from proxies, parts and members whose walls and slabs do not cover the footprint draws those elements as light outlines (no furniture or pipes), and the page opens on the level with most issues. A whole-model plan no longer prints wall names as labels, keeps the cells of one storey, drops labels that collide with each other or the scale bar, and tags each issue with its level when they are on several. An issue without a level takes the storey of its pin height, so the interactive 3D level buttons have names. The page title and file name no longer start with "file" or end with the extension.
- **See-through works on models whose facade is not walls.** The outside of the building now includes facade pieces: curtain-wall members and plates, building element parts and proxies. A part follows the element it is aggregated into (IfcRelAggregates is kept as `relations.parts`), and a piece counts when it lies on the building outline or at its skin, so the S_Office model (1961 proxies, 650 parts, 10 walls) ghosts its glass facade instead of 26 elements; the outline is built from these pieces too, and a far-off marker, a fence across the site or a flat kerb no longer stretches it. Outer-wall counts on the other test models are unchanged. When a target finds very little (under 1 % of the model, or under 20 elements and 10 %), the strip says so with a hint, for example "Only 26 elements found as outer walls. Try Shell or All walls.", and the tooltip lists the classes. A selected element is now drawn in front in See-through, so one inside the building shows through the solid walls. The Blender export docs now say that role collections (`XRAY_Focus`, `XRAY_Context`, `XRAY_Other`) never overlap, and that an object may also sit in one group collection (`XRAY_Occluders` holds the same objects as `XRAY_Context` when the context is ghosted).

## v52 - 2026-12-13

- **One Export menu; namespaced Blender rules; Save the IFC as well.** A new **Export** button in the top bar (and `Shift+E`, action `export.open`) lists every export in five groups (Model, Look, Pictures & film, Issues, Data), each with a one-line description, and says why a row cannot run. **Export to Blender** moved there from the Presets drawer (the Style select still offers the presets). Rule facts have namespaces: `view.focus`, `view.occluded`, `view.context`, `view.normal`, `view.hidden`, `view.selected`, `view.tinted`, `view.seeThrough`, `model.exterior`, `issue.anchored`, `ifc.class`, `ifc.storey`, `ifc.<Pset>.<Prop>`, `ifc.attr.<Name>`; the old names still parse, stored groups are converted, and errors suggest the right name. In Blender every styled object gets `xray.gid`, `xray.class`, `xray.role`, `xray.group` and `xray.alpha` (bookkeeping is `xray._orig`; old scenes still restore). The dialog has **Save the IFC as well** (one zip with the script and the IFC; operator parameter `ifc`), uses the app's font, and shows "0 now" instead of a warning for built-in groups that match nothing. Manual 6.4 and 19.0.

## v51 - 2026-12-12

- **Export to Blender: settings groups.** The Blender export dialog has a **Groups** section: an ordered list of groups, each with a match and the Blender settings its elements get, and the first group that matches an element takes it. Match by a rule over facts of the element (`occluded = true`, `focus = true and ifcClass = IfcWall*`, `Pset_WallCommon.IsExternal = true`; facts focus, occluded, context, normal, hidden, selected, tinted, exterior, seeThrough, issueAnchored, ifcClass with wildcards, storey and any IFC property), or by a list of GlobalIds, a saved set, or the selection (**Add from selection**, **Add from set**). Settings: colour, opacity, desaturate, emission, roughness, metallic, wireframe, cast shadows, holdout, visible in render and viewport, show in front, collection name and object pass index. Each row shows a live count and warns when a rule matches nothing or does not parse. The script carries an editable `GROUPS` list; each group is a collection and, when it changes the material, one shared node group `XRAY_GROUP_<name>` (Opacity, Desaturate, Emission strength, Colour mix) that restyles all its objects. The built-in groups (Focus, Occluders, Context, Hidden, and See-through while that mode is on) mirror today's look. Saved as the setting `export.blender.groups` (kept in this browser); `view.exportBlender` takes `groups` and `groupsFile`. The export is also faithful to the **See-through** mode now (its opacity and colour loss, look name See-through). Manual 6.4.
- **Field page: See-through in the pictures and in the 3D view; no file size limits.** The export look **See-through: outer walls faded** (dialog, `look = seethrough`, and the top-bar mode now maps to it for **As on screen**) draws the plan, the area picture, each issue's close-up and the PDF's close-ups and site plans with the outside of the building (outer walls and their windows and doors; with the studio's shell target also the roof and exterior slabs) faded and grey, the inside solid and the issue's element solid and highlighted; the values are the studio's See-through settings (the shell at 0.2 and 0.8 without them). In **Rotate 3D** a **See through** button opens one row: **Outer walls**, **Shell** or **Everything but the issue**, and one **Fade** slider that lowers the opacity and the colour together; the issue's element is never faded, the pins stay on top, it is off when the page opens and the page remembers it. The mini-model pack tags each batch as outside wall, outside roof or other (a backwards-compatible addition: older pages and older packs still open). The five buttons fit a 390 px phone. The pictures are no longer stepped down to fit a size, the 5 MB warning is gone, and the mini-model has no byte budget, only the triangle cap of 150,000 that keeps a phone smooth (the dialog's size and time are information). The manual's Look and field-page sections were brought up to date (per-issue cut heights, Rotate 3D, no size ladder), and `xray-pack.md` has the measured size of the packed viewer.
- **See-through mode.** A sixth top-bar mode, **See-through** (`Shift+5`), for a simple ghosted look: the outer walls (with their windows and doors) are drawn as pale grey ghosts and everything else as it is, so you see the inside. A strip under the bar picks the target (outer walls, the whole shell with roofs and exterior slabs, all walls, or everything but the selection) and has two sliders, **Opacity** (0.05 to 1) and **Colour** (how grey, 0 to 1). The viewer reads `IsExternal` from the IFC and falls back on the outline of the storey for walls that do not have it. Settings `view.seeThrough.*`; the mode, its settings, saved views, presets and share links round-trip; scripts use `mode see-through` and `set view.seeThrough.opacity to 0.3`. The exterior detector (`src/model/exterior.ts`) is a pure function of the element list. Manual 4.4.
- **Field page: close-ups of the issues.** The 3D picture of each issue is now a close-up framed on its element (about 5 m of surroundings, never closer than 8 m, as the interactive 3D flies), three-quarter from the side the element faces, cut 1.2 m above the issue's floor in the Cutaway look, the element highlighted, the pin ring kept and only the neighbouring pins that are in view drawn. The area picture is unchanged. The PDF field sheet and `--render` pictures share the same framing. Size of the pictures is unchanged.
- **Field page: text you can read in dark mode and in the sun.** With the phone in dark mode the page used to turn its text light grey on white surfaces, so the title, the list and the card nearly vanished. The exported pages now have one colour system (custom properties on `:root`: background, surface, text, muted text, border, accent) with a real dark theme for every surface, body text at 7:1 or better and the grey meta text (type, status, list header, switches) at 4.5:1 or better in light, dark and Sun. The plan and the pictures stay light; **Rotate 3D**, the 3D buttons, the scale bar and the north arrow carry a solid chip or halo, and the scale bar's "0" is no longer clipped. In Sun mode the photo button and the card grip are no longer drawn as empty boxes. `bench/lib-contrast.mjs` measures the contrast of every visible text (used by `bench/smoke-field-marks.mjs`).
- **Field page: reading first.** The page now opens in **Read** mode: the plan, the 3D picture and the text of the issue, and nothing else. The marks, note and photo, the Next bar, the "n of N done" count, **Send** and the **To do** filter are in **Update** mode, which you turn on with **Update this walk** in the new **⋯** menu (kept per file on that device), or by opening the file with `#update` at the end of its address. The **⋯** menu also holds Locate, Follow me, Compass, Heading up, Nearby, Fit the plan, **High contrast (sun)**, Open in Maps, the layout buttons (desktop) and About this file; when marks are not yet sent it carries a dot and says how many. The floating **Sun**, **Fit** and **Locate** buttons are gone from the page (Sun is only in **⋯**), and so are the Previous / Next buttons of the properties panel and of the 3D picture, its header and its caption. The list shows its Distance column only while locating.
  The selected issue is a **card** that is prose: the title (up to three lines), two lines of facts (type, status, priority, due; level, place, assignee when the file names people), and the description in full, with the old property groups behind **Details ▸**. On a phone the plan or picture ends where the card begins (nothing is under it, and the plan refits until you pan or zoom it), the card is as tall as its text up to half the screen, the grip toggles it to a one-line strip, and **×** goes back (it clears the selection; the old More / Less / Close buttons are gone). A landscape phone and a desktop show the same card as a column.
  With nothing selected a phone shows the **list** as the card: the head ("5 issues") and three rows (dot with number, title, status), and a drag up on its grip shows more. A tap on a row selects it, and **×** comes back to the list at the same place. The full-screen list and the **Menu** button are gone; on a desktop the list is a 240 px column of one line per issue, with quiet sort heads. Manual 15.4b. The top bar is 40 px, and turned sideways there is no top bar: the **⋯** button sits in the header of the list or the card. The compass is a small north arrow. On a desktop the page is three columns: list, plan and 3D side by side, and the card.
  **Picture in picture** (phone, portrait and landscape): the Plan / 3D switch of the top bar is gone. The stage shows the plan or the 3D picture, and a 104 by 78 px inset at its bottom left shows the other, both of the selected issue (the issue's own picture with a red ring, or the plan with the issue ringed); a tap on the inset swaps them and keeps the issue and the card. The inset's 3D picture is an image, its plan is a non-interactive `<use>` of the plan (the live plan is never moved), and there is still only one WebGL canvas, which pauses while the plan is on the stage.
  **3D that shows where the issue is.** The interactive 3D now keeps the room around the issue in view: the camera stands far enough that about 5 m around the pin fit the pane's narrower side (never closer than 8 m), so walls and openings are on screen and the pin is not a red slab; the red ring keeps about the same size on the screen. The toolbar is one row at the bottom (Top, Cut -, Cut +, Reset; Home is now Reset and the Picture button is gone), and the pill that starts it is **Rotate 3D** at the bottom right of the picture. A caption that is only the pin's number ("#2" beside the pin that shows 2) is no longer drawn on the plan, in the 3D pictures or in the interactive 3D; captions with other text stay (on a phone zoomed out they lose their leading number).
- Field page on a phone (superseded by "reading first" above: More/Less are gone): the issue sheet read first. It shows the title, one line of type, status, priority and due date, and the description (three lines when the sheet is closed, all of it at half height), then the marks, note and photo, then the picture and the details. A **More ▲** / **Less ▼** button opens and closes the sheet, and a tap on the description opens it. On a portrait phone the plan fills the width and the 3D picture shows only under the **3D** button.
## v50 - 2026-12-11

- **Field page: an optional 3D mini-model.** Export for the field has **Interactive 3D (adds about N)** under More options (off by default, and off gives the same file as before). It packs the parts round each issue (3, 5 or 10 m, from 0.5 m under the floor to 1.5 m above the pin) in a small format of its own, within 150,000 triangles and 1 MB for 20 issues, and the page opens it from an **Open 3D** button: turn, pan and zoom by touch, tap a pin to select the issue, cut up and down, level chips, no frames drawn when idle. A phone without WebGL keeps the picture and says so; the page still asks the network for nothing. New operator parameters `model3d` and `model3dRadius`.
- **Field page: a phone shell and one Next bar.** The exported live page is now built by a small TypeScript runtime (`src/field`, one script of about 30 KB, checked by the type checker and unit tests). On a phone the top bar is 48 px, the plan fills the screen and does not scroll, the selected issue is a bottom sheet, the list and "About this file" are full-screen overlays, and every target is 44 px with text of 12 px or more; sideways the plan keeps at least 45% of the width. One **Prev / Next** bar replaces the pairs: with a position it says **Nearest: #5** and how far (even 8,000 km away), without one it walks level and number order.
- **Mark issues on site and send them back.** The page lets a person mark an issue Done, Not done, Cannot reach or Question, add a note and a photo (kept on the device, still there after a reload), and **Send** writes one `.bcfzip` in the page (share sheet where the phone has one, a download always). The file has no device position, no name unless typed, and photos without EXIF. The dialog option **People on site can mark and send back** is on by default.
- **Import a field return.** Importing that `.bcfzip` merges it: status from the field, comments and photos added once (by GUID, so a second import changes nothing), unknown issues added, and where the office changed an issue after the export the office status stays with the label **Changed on both sides** and a comment of both values. Manual 15.4b and 17.4a.
- **Field export: pictures and plan that show the issue.** With the Cutaway look each issue's 3D picture is cut just above the level of that issue (1.5 m over its floor, never under its pin), framed on its element or pin, with a red ring at the pin, so one high issue no longer switches the cut off for all and a house picture no longer shows the roof over the issue. The plan is cut at the level too, with pale slabs and dark walls, and a page with issues on several levels carries a plan for each and shows the one of the selected issue. Pictures are 960 x 600 for 20 issues or fewer, and each sits in a block of its own that the page reads only when it shows the picture. The PDF sheet shows the Level in its header and in the cover table, the close-up with its ring, and a larger site plan in the page's look. Sun mode now keeps all text at a contrast of at least 7 to 1.
- **Field export: Sun mode and an On-site box.** The phone page has a **Sun** button (48 px, remembered on the device) that switches to black on white with heavy outlines for reading in bright light; the page also follows the phone's high-contrast and dark settings. Each PDF sheet ends with an **On site** box: tick boxes Done, Not done, Cannot reach and Question, three ruled note lines, date and initials. "Created: unknown, 2026-12-10" now reads "Created: 2026-12-10" when nobody is recorded. Manual 15.4b.
- **Export for the field: a dialog in the order you decide.** The first screen (no scroll on a laptop, at most eight choices) has the **Title**, **For** (Phone walk, Print pack or Both), **Which issues** and **What it shows** (3D pictures, GPS, Photos, Captions: None, Number, Number and title or Custom); look, layout, compass, heading-up, progress, per level and the page options are under **More options**. The summary line says "about 1.5 MB, about 30 s" before anything is drawn and warns above 5 MB; a plan **Preview** shows the look; **Stop** ends a running export with the view as it was. Options and the title are kept per project. The title starts as "<model> walk <date>". Photos and Look are one choice for page and sheets. Manual 15.4b.
- **Export for the field: choices that work.** The dialog switches off what cannot work and says why under it: Site progress marks without a 4D plan, GPS without a model location, Compass, Heading-up and Nearby without GPS, Photos when no chosen issue has one, One page per level with one level. **All issues** is a row, every row shows its count, "Within N m of issue #999" says "There is no issue #999 (the list has #1 to #20)", and issues without a pin are named with a **Select them** button. The title is now the file name of the page, the PDF and the zip (`L2-walk.html`, `.pdf`, `.zip`); `issues.report` takes `fileName` and `issues.overheadBatch` takes `zipName`. Manual 15.4b.
- **Field export: cutaway by default.** The plan and the 3D pictures of **Export for the field...** are drawn cut just above the highest issue, so roofs and upper floors no longer hide the rooms. The dialog has **Look of the plan and pictures** (cutaway, as on screen, solid, ghost, x-ray, glow); the operator takes `look`.
- **3D pictures in "Export for the field".** The HTML page now carries the 3D pictures the plan view's own HTML export always had: one overview of the area and, when you click a pin or open the properties panel, a 3D picture of that issue (the first 60 of a page). The viewer draws them with its own renderer and puts your view back; with both off the page starts with the plan. PDF sheets of issues without a stored snapshot (made from a photo, a quick create or a pin) now get a "Model view" drawn from the model: the issue's saved view, else its element, else its pin. The dialog has the choices and shows "Drawing 3D pictures 12/40...". The operator `issues.exportField` takes `pictures` (`none`, `area`, `issues`, `both`) and `modelViews`, `issues.overhead` takes `render` and `area` in the viewer too, and scripts say `with 3d` or `no 3d`. Manual 15.4b.
- **Lists and records in scripts.** Animation scripts and tasks now have real lists and records: `[1, "two", it]` and `{status: "Closed", priority: "High"}`, nested up to 16 levels (10 000 items, 1 000 keys). Read them with `item 2 of L`, `item -1 of L`, `items 2 to 4 of L`, `the first of L`, `the number of items in L`, `the status of R` and `field "k" of R`; change them with `put v into item 3 of L`, `append`, `prepend`, `insert v into L at 2` and `delete`; test with `L contains v` and `R has field "k"`; and use `sort L by field`, `reverse`, `unique`, `join`, `split`, `sum`, `min`, `max`, `keys`, `json` and `fromJson`. `repeat for each v in L` and `repeat for each k, v in R` loop over them. In tasks `the result` of an operator is the real value (and still reads as the same text), and operator parameters take them directly: `run issue.bulkUpdate(ids = [12, 14], fields = {status: "Closed"})`. The comma text lists of earlier scripts keep working. New diagnostics `list.*` name the line. Grammar section 4 and `web/docs-features/script-tasks.md` (example 11).
- **Select issues on the plan.** Shift-drag on the plan selects the pins in the box; a plain drag still pans, and drawing the export area moved to **Draw export area** in the plan's gear menu. While several issues are selected the Issues list shows a checkbox column and Properties shows a summary (count, shared or mixed status, priority, type and assignee, and a menu to set one on all of them). The 3D page of the field export now has the pin captions that the plan, the live page and the PDF already had.
- **Open, add and remove a model by operator.** `model.open`, `model.add` and `model.remove` change which files make up the model. In the viewer give a URL or a path relative to the page; a file of another site is read only after you confirm. On the command line give a file path (`xray run model.open --param path=a.ifc`). Over MCP give a URL only. Task scripts can call them too.
- **View settings in shots.** Every `view.*` setting a film can change (`view.xray.enabled`, `view.sightlines.alphaMax`, `view.modes.peel.slope` ...) is now a field of a shot: `shot.set`, `shot.get`, `shot.describe` and the shot diff take it by its settings path, the Edit shot form has a folded **View settings** group that lists the values that differ from the defaults, with **Add setting...** and **Remove**, and the values are written into the shot under the old parameter paths, so older viewers still read the shot. A change drops the thumbnail. Manual 13.2a, `docs-features/shots.md`.
- **One scheme for stored settings.** Every setting kept in this browser (sidebar and dock state, navigation speeds, key bindings, help tips, record and still options, issue captions, plan split, issue tree grouping, Gantt panel and more) is now under the key `xray.s.<setting path>`, one JSON value per key, and plugins reach it only through the settings API. The old keys (`xray.sidebar`, `xray.dock`, `xray.keynav`, `xray.record.options` and about 25 more) are read once at the start, moved to the new key and removed; old names still work in `settings.get` and `set`. Secrets and collections keep their keys. Manual appendices B and G, `docs-features/settings.md`.

## v49 - 2026-12-09

- **Task scripts.** A script that starts with `script task` runs one statement after another on the open model instead of playing: `run issue.bulkUpdate(...)`, `settings.set`, `still.take` and any other operator, with `the result`, `ask`, `answer`, `confirm`, `stop task`, `global`, key-value text and new text, maths and date functions. A destructive operator asks first; the whole run is one Undo step; the Script tab shows **Run task** with progress and Stop, the palette has **Run task...**, `xray run-task` runs it from the command line and `script_run` accepts it for agents. Ten worked examples are in `web/docs-features/script-tasks.md`.
- **Operators for what the screens do.** Scripts, the command line and agents can now edit as well as read: `issue.update`, `.bulkUpdate`, `.comment`, `.delete`, `.setPin`, `.setViewpoint`, `.get`, `.list` (person fields stay hidden unless asked); `flythrough.*` (create, rename, duplicate, delete, keyframe add, update, move and delete, set, export, import); `film.record` with the Record dialog's options, and `film.play`, `.pause`, `.stop`, `.seek`, `.state`; manage `sets.*`, `preset.*`, `scripts.*` and shots; `fourd.load`, `.baseline`, `.link`, `.assign`, `.activities`, `.config.save`, `.config.load`, `.play`, `.pause`, `.stop`; `classify.override.set` and `.clear`; `clash.raiseIssues` and `penetrations.raiseIssues`. Edits can be undone and are written to the ledger. See the operators chapter of the manual.
- **Shots.** A saved view can be edited as a shot: **Edit shot...** in the Views row menu has the camera as azimuth, elevation, roll, distance and lens (with a live preview), a caption, a 4D date, tags, notes and still settings, and **Take still...** saves a PNG or JPEG at a size you choose. New operators `shot.list`, `shot.get`, `shot.describe`, `shot.go`, `shot.save`, `shot.set`, `shot.rename`, `shot.duplicate`, `shot.delete`, `shot.move`, `camera.get`, `camera.angles`, `camera.named`, `still.take` and `still.batch`; the script statements `fly to shot "Name"` and `camera azimuth 45 elevation 30 ...` or `camera iso ne fit model`; `export picture(...)` takes width, height and format. Old view files load unchanged. Manual 13.2a, `web/docs-features/shots.md`.
- **One place for settings.** Every user-facing setting now has one dotted name (`view.xray.enabled`, `fourd.gantt.height`, `film.still.width`, `keys.bindings`...) in a single registry, with its type, default, range, scope and the old names it replaces. New operators `settings.get`, `settings.list`, `settings.describe`, `settings.set` and `settings.reset` (palette, MCP and command line; the read ones also in scripts), and `settings.export` and `settings.import` for an `xray-settings/1` file that holds only the values that differ from the defaults. Keys, tokens and passwords are never settings and never exported. Animation scripts accept the new names in `set` (old names still work, with a warning and a fix), and an unknown name suggests the nearest one. The full list is in `docs-features/settings.md`.
- **Export for the field.** One command, **Export for the field...** (top of the Issues list, the selection bar, the ... menu and the palette), makes an interactive HTML page (plan and 3D, GPS "You are here", compass, heading-up, Nearby, photos, site progress) and/or PDF sheets (summary, then a sheet per issue with the 3D view, plan, a plan of the pins around it, photos and fields) for the selected issues, the list, the open issues or those within N m of an issue on the same level; one page per level is optional, the last choices are remembered. Issues can be multi-selected (Ctrl or Cmd click, Shift click range, Select all shown, Clear, Set status for all). New operators `issues.select`, `issues.selection`, `issues.report` and `issues.exportField` (`ids` also on `issues.overhead`), and the script statements `select issues within 10 m of issue 12 on the same level` and `export field "Level 2 walk" as html with gps, compass, nearby`. The HTML export was never lost, only buried in the plan's gear and the PDF in a collapsed block. Manual chapters 15.4b and 23.3.
- **Captions beside pins.** Number, identifier or serial, tags, one property and the title (cut at 24 characters) next to the pins on the plan, in the exported page and on the PDF sheets, laid out so that none covers another (the lowest priority is left out when crowded, hover shows it). People are never named unless a person property is picked; secrets and private properties are never printed.
- **Photos without a tab, picking on pins.** The camera button (toolbar and Issues list) opens the camera on a phone (with "Choose a file instead"), marks the photo up, then asks **Add to issue** (selected issue first, then the nearest) or **Create new issue**. Ctrl/Cmd or Shift-click on a pin in 3D or on the plan picks several issues; the Issues list menu turns pin captions on and off in the 3D view and on the plan.
- **Nearby is one row.** In the viewer's plan and on the exported page Nearby is a single row (options, Prev, "3 of 7 - 18 m NE", Next) with the options in a popover, so it no longer takes a third of the plan in the split view. `issues.overhead` takes `compass`, `headingUp` and `nearbyMode`.
- **Classification tab: one aligned table, and EPD links.** The selected element's classes are one table with the columns Name, Code, Label, Source and Action that line up in every row (long values cut off with a tooltip, no Label column on a phone): the group **From the model** (IFC class, predefined type, object type, material, the file's classification references) and the group **Facets (XR_)** with the confidence, source and a **Set…** picker; several selected elements show the common value or **mixed**. A new **EPD** section links elements to an Environmental Product Declaration by Material facet value (the main way), by a named set or per element, and says which level an element's EPD comes from. It has an EPD library (id, programme operator, name, URL, declared unit, GWP A1-A3, valid until, note) with add, edit, remove and JSON or CSV import and export, a warning for an EPD past its date or a missing or unfitting unit, and **Colour by EPD** (linked, expired, missing). Save IFC writes the `XR_EPD` set and a saved file is read back; the classification JSON gets an `epd` block; operators `classify.epdList`, `classify.epdLink` and `classify.epdImport`. Nothing is looked up on the network and a link opens only on a click, in a new tab with noopener. Manual chapters 18A.1 and 18A.5, appendices C and G.
- **One tab for properties and issue details.** The right sidebar no longer has an **Issue** tab: **Properties** shows the details of the selected issue (title, fields, photos, views, comments, linked elements, What's nearby, actions) whenever one is picked from a pin, the Issues list, the plan, Nearby, the dock, a BCF topic or an `issues.*` operator, and the element properties again as soon as you select an element. A line over the tab says **Issue #12** or **Element ...**, with **Show element** / **Show issue** to swap when both are set; the issue's elements are in a collapsed **Linked elements** group. The old pin button that docked the details is gone (the details are always in Properties on a computer; a phone keeps them in the Issues sheet). A saved layout on the old `issue` tab opens on Properties. Manual chapters 03 and 15.
- **Issues of other models are not listed.** The **Other models** group is gone from the Issues tab. The list, the counts, the PDF report, Nearby, the BCF export and the exported pages hold only the issues of the open model; issues of other models stay in storage and come back when that model is opened. Manual chapter 15.
- **The Gantt follows the 4D tab.** The 4D Gantt chart shows only while the 4D tab is the selected tab of the right sidebar, and comes back as you left it (open, collapsed or closed); a film that plays or records keeps it up. `Shift+G` on another tab switches to the 4D tab and opens the chart. Manual chapter 27.6A.

## v48 - 2026-12-08

- **4D film: calmer picture, controls for the look.** The date badge and the "Now" badge are one status line at the foot of the film's Gantt panel (alone as a slim bar when the Gantt is off), in the video and in `xray-4d render` too, and captions keep clear of it. The colour legend is a narrow vertical stack at the right under the S-curve ("+N more", narrower on a phone). The view cube and section strip fold while a film plays or records and come back after (Style: **View cube while playing**, on by default; never in a video). New Style options **Inactive work** (0 to 100 %, grey out the work that is not under way, default 0) and **Temporary works** (off, on, alpha with an opacity), also in a **Look** part of the Play bar that works live, the script statements `inactive N %` and `temporary works off|on|alpha N %`, and `xray-4d plan|render|all --inactive-desaturate N --temporary-works off|on|alpha:N`. Old 4D files stay valid. Manual chapters 27, 27A, 27.6A and 32.

## v47 - 2026-12-08

- **Script errors with a technical trace.** Every message of the animation script language keeps its plain sentence and hint, and now also carries a `trace` for a developer or an agent: the phase (`lex`, `parse`, `compile`, `prepare`, `run`), the grammar rule path (`Script > Statement > Simple > SelectStmt > Elements > Relation`, names from the grammar page), the token found, the words that would have fitted, what the compiler was resolving (an operator and the JSON-schema path and keyword that failed, a column and its namespace, a collection and its field) and the source line with a caret. The Script tab shows it under each problem in a collapsed **Details** line and has a **Copy details** button; `xray film --check --verbose`, `xray-4d script --verbose` and the skill checker `xrayanim_check.mjs --verbose` print it, `--json` carries it, and the agent tools `script_check` and `script_run` return it. A bug inside the parser or compiler is no longer thrown at the caller: it becomes the error `internal.error` ("Something went wrong inside the script compiler at line N.") with the JavaScript error and its stack. There is no fix button; correct the text yourself. See `animation-script-errors.md` and manual chapter 23.2.

## v46 - 2026-12-08

- **4D Gantt chart.** The 4D tab gets a **Gantt** button (`Shift+G`): a bottom-docked, resizable, collapsible chart (a bottom sheet on a phone) with one row per activity grouped by the work breakdown, critical, trade, progress, baseline and milestone marks, a key, filter, zoom and pan, tooltips, and a date line synced with the 3D view and the film; press a bar to jump and select, select in 3D to mark bars. The film style gets `gantt: off|strip|panel` (default strip), the script statements `gantt expand|collapse|strip|off`, the Record start state follows the interactive panel, `xray-4d render --gantt`, and the operator `fourd.ganttShow`. Manual chapter 27.6A.
- **4D: schedules from Microsoft Project, Excel and the model itself, and a baseline in the viewer.** Open a Microsoft Project XML (`.xml`), a CSV table saved from Excel (`.csv`, comma or semicolon, flexible column names, day/month decided from the data or refused with the column named) or a P6 `.xer` with the same Open schedule button or a drop on the viewer (the format is found from the content; a `.csv` that is not a schedule is not taken for one). A model saved with 4D, or by another 4D tool, offers **Use the schedule in the model** (IfcWorkSchedule, IfcTask, IfcTaskTime and the sequences are read back: same codes and dates). **Baseline** opens an earlier version in any of the formats; the variance view compares against it, the summary names it, it is kept with the model and can be cleared. `xray-4d inspect`, `link`, `plan` and `all` take the schedule (and `--baseline`) in any of the formats. New samples `fzk-haus.mspdi.xml` and `fzk-haus.csv` give the same plan as the XER. The activity ID rule of each format is in chapter 28.1A.
- **4D site progress.** Record what is built, on site or in the office, and see the film, the variance view and the S-curve against it without a new P6 export. The 4D tab gets a **Site progress** section: select elements in 3D or pick an activity, mark it Started, Installed or N % with a date (today by default) and a note, undo or remove records, switch **Apply site progress**, and save or open a `.progress.json` (kept per model and schedule in IndexedDB). The newest record per target wins, element records roll up to their activity by element count through the accepted links, an activity record beats the roll-up, only records from the data date on apply (the schedule you opened is never changed), and records that do not fit (older than the data date but ahead of P6, taking back work P6 has complete, unknown activities, unlinked elements) are listed as conflicts in the section and the link report. Exported issue pages can carry **Field progress** (`progress`, `--progress`, `--progress-plan`, the gear's Export group): tap a pin, mark the activities near it Started, Installed or N %, offline, and save a `.progress.json` that holds activity codes, states, dates and notes but no position and no name; the viewer opens it by button or drop. Also the script column `fourd.siteProgress`, `xray-4d plan|link|all --progress`, and the operators `fourd.progressList` and `fourd.progressMark`. Manual chapter 27B.
- **Photos on issues, easy on a phone.** Add a photo to an issue from the Issue tab, the Issue dock, the quick create form or the camera button of the toolbar (phones open the camera or the gallery, desktops take files, drops and pastes), mark it up full screen with arrows, circles, freehand and text, and see thumbnails, a swipe and zoom viewer, the pin hover card and the PDF report. Pictures are made upright, scaled to 2048 px and re-encoded; a photo keeps its own time, position, altitude and direction (shown with a Located badge, offered for the issue pin, carried in BCF, the report and the exported pages) but nothing that names a person or a device (owner, serial numbers, maker notes, software); the markup stays a layer you can edit again; they live in the browser's IndexedDB, with undo for delete and a storage warning. BCF carries the photos and the markup; the exported HTML pages embed them only with the new `photos` option (off by default, `--photos`); operators `issues.photoAdd`, `issues.photoList`, `issues.photoRemove`.
- **Operators: the fifth tranche.** 26 more commands run through the operator registry with the same keys, labels and palette entries: BCF import (`bcf.open`: the command line reads a `.bcf` or `.bcfzip` and reports the topics, comments and viewpoints), classify all, review and stop, the penetration analysis, point cloud open and show/hide, sheets open, list and back, play saved views, frame, zoom, the view history, the next and previous selected element, the focus regions, the revision walk, a fly-through keyframe and the hover card. `bcf.open`, `classify.all` and `classify.review` run without the viewer; new read operators `clash.list`, `plant.connected` (headless) and `fourd.stateAt` (headless on a plan file) give the data of the script extensions. The reference of chapter 36 is regenerated, with a Try it step for `bcf.open`.
- **GPS page and issue plan: Nearby.** Press Nearby to flip through the issues within 10, 25, 50 or 100 m of you (Near me) or of an issue (Near this), nearest first, with big Prev and Next, a swipe, the arrow keys or `[` `]`, wrapping at the ends, "3 of 7", "18 m NE" and the turn hint, a same-level toggle and a count ("7 within 25 m"); the order only changes when it really does (3 m), your position stays in the page, and `nearby` (5 to 500 m) sets the starting radius in `issues.overhead`, `issues.overheadBatch`, jobs, scripts, the gear's Export group and `--nearby`; long-press or right-click any pin (or type its number in Near #) for Work near this, which locks that issue as the anchor with its own ring, and `nearPin` (`--near-pin`) opens a page on it; the Issue tab and every exported page's properties panel have What's nearby (no GPS needed: plan distances, the five nearest with "12 m NE", Show all, a row flips and the anchor stays, Re-centre here only on a press).
- **Exported issue pages: a properties panel and a layout the viewer can change.** The HTML pages of `issues.overhead` (the plan with its table, the plan with the 3D picture and per-issue shots, the live map page) get a collapsible panel on the right (about 300 px, 240 to 480 px by dragging) with the selected issue: number, title, type, status, priority, level, area, position, description, dates and its property sets as key : value groups, and its own picture; a pin of the plan or the 3D picture or a table row opens it, Previous and Next follow the table's sort order, Escape closes it, and on a phone it is a bottom sheet. A layout bar in the page header shows or hides the plan, the 3D picture and the panel, the dividers drag, and the layout is kept in the browser. Without the `people` opt-in the page holds no assignee, author, modifier, comment author or property that names a person, and never a token or key (`personField.ts`). New export options `panes` (both, plan, 3d) and `panel` (open, closed, none) on `issues.overhead` and `issues.overheadBatch` (and per job in jobs.json), in the gear popover, in `export issues.overhead(...)` and as `--panes` and `--panel` of `xray`; the page grows by about 12 KB of script, style and markup plus about 0.4 KB per issue (the 400 KB budget of the size smoke is unchanged: the whole Process-Plant page is 312 KB).
- **Animation scripts: clearer error messages.** Mistakes point at the word that is wrong and say what would fit: an unknown collection, field, column (`fourd.percnt` → `fourd.percent`), extension, operator parameter or relation word (`withn` → `within`) gets a did-you-mean and, when the match is close, a one-click fix; `select`, `fly to`, `highlight`, `ghost` and `desaturate` warn when nothing matches; a time with no unit is a warning with a fix; every message has a stable code. Times can be in minutes (`wait 2 minutes`), and the issues loop takes the same `where status = "open"` as the other collections (the quoted filter still works).
- **Animation scripts: the extension kernel.** Scripts can now be extended without touching the language core: a registry of extensions (statements, sets, relations, collections, columns, messages, help), `use <extension>`, one generic `repeat for each <item> in <collection>` loop (elements, sets, storeys, issues), element relations (`everything except`, parentheses, `within 1 m of`), distances with units, messages with codes and recovery (one mistake, one message; name errors on other lines still show), and a prepare step for data an extension works out before the script runs. Existing scripts compile to the same scores.
- **Animation scripts: look.** `ghost`, `desaturate`, `highlight`, `clear look`, `legend` and `tint ... by <field>` now work. Colour elements by a column or property (text gets a colour per value, numbers go into steps along a ramp), ghost and grey out what is not the point, and put a colour key on the picture; it is part of a recorded film. A ghost stays when elements are hidden and shown again. When a ramp is given for text, the message offers to leave it out, and a field with no values suggests the nearest column or property of the model.
- **Animation scripts: clash, 4D, revision, plant and scan data.** Scripts can now use the data of five tools. `clashes`, `clashing`, `clashing with` and `repeat for each clash in clashes` (worst first, nearest, by route or storey) count exactly as the Penetrations panel does, and `the count of clashes` is the number of clashes. `late`, `ahead` and `not started` work for a date too (`late at date "2027-03-01"`), as do `active`, `completed` and `critical`; the activities of the plan and `fourd.*` columns come with them. `use revision "earlier.ifc"` gives `new`, `changed`, `changes` and `deleted` and the loop over changes; the comparison is made in memory and stores nothing (new operator `revision.diff`, read only, never in the ledger). `connected to`, `upstream of` and `downstream of` (connections worked out from touching ends when the model has no ports; the flow starts where `use plant flow from` says), the `systems` loop and `plant.*` columns cover plant models. `use scan` has the grammar and says when no point cloud is open; the per element deviation numbers are not built yet.
- **Animation scripts: no `use` line needed.** An extension turns on the first time a script uses one of its words, including a column inside a `where` (`revision.new`, `fourd.percent < 50`) or a relation (`connected to`); the data is prepared before the script runs, and prepared again when another model is opened or the model is reloaded. `the count of` also takes a collection (`clashes`, `changes`, `activities`, `systems`, `issues`, `storeys`), and `hide`, `isolate`, `label` and the other statements refuse `deleted` elements with their own message.
- **Animation scripts: zones and film.** `zone`, `route`, `remove zone` and `inside zone` draw planning shapes (disc, sector, route ribbon) on the model, and the film words `subtitle` and `chapter` plus `export film.picture(name = ...)` give a recording its subtitles (.vtt), chapters (.chapters.vtt) and stills; the new command `xray film script.xrayanim model.ifc --out DIR` records a script to a video with those files and a film.json.
- **Animation scripts: two more examples.** The Examples menu has a progress picture of the FZK-Haus (done in colour, the rest ghosted) and a clash round of the process plant, and the Script chapter of the manual lists the extensions with their pages.

## v45 - 2026-12-07

- **Thirty more viewer actions are operators.** Cleanup (preview, hide, restore), `config.save`, `config.load`, `config.restore`, the concrete rebar export and import, the drawings (new, JSON, PDF), the revision compare and report, the point cloud deviation and ICP refine, the section box and plane, clearance, the peelback and behind-only modes with their steps, x-ray, the imaging style, the storey steps, and classify selection, colour and decisions export now run through the operator registry, with typed parameters and a safety class (toggles take `state` = on, off or toggle). Keys, labels and palette entries are as before; the operator ids are the action ids. Three run with no viewer: `xray run revision.compare model.ifc --param earlier=old.ifc` (by GlobalId and attributes, no geometry), `revision.report` (CSV and summary under `--out`) and `config.save` (the default configuration), and `classify.selection` classifies the `--select` elements by rules. The rest are refused on the command line with exit code 2. Names you type (`markup.new` title, `config.save` name and description) are private and never reach the ledger. Manual 36.
- **Export to Blender: the selection highlight and ghost haze.** The selected elements get the viewer's highlight colour (orange `1, 0.85, 0.2`, mixed 35 % in sRGB numbers as the renderer does, its own constants) into the colour the surface is lit from, instead of keeping their own colour; `STYLE["highlight"]["enabled"]` and the dialog's Selection highlight switch it off (parameter `highlight`). Ghosts now draw front faces only like the viewer's ghost pass (a closed solid is one layer, not two: `STYLE["ghost_cull_back"]`), and the light rig follows the viewer's (sun 1.73, sky light 0.42 with the background at full strength), which was about 1.8 times too bright. The focus in front is now a second view layer of the same scene (`XRAY_FocusLayer`) composited by depth mask, not a second scene: one render job, so Blender 4.2 no longer loses it now and then. In the plant case the focus region of the picture without focus in front is within 15 % of the viewer's and the highlighted pipe has the viewer's hue within 0.03 (`tools/blender_check.py`, Blender 4.2 and 5.3).
- **Export to Blender: what you see, exactly.** Each element now carries the colour the viewer draws (its own IFC or style colour or tint, not the mean of its class) and, from the live view, the opacity of its ghost for the current camera (the sightlines after the easing has settled), with its role. They are written as a palette and groups (about 220 KB for the process plant) and stored on each object (`obj.color`, `xray_opacity`); one material per shader reads them through an Object Info node. Elements with several material slots (window frame and glass) keep each slot's colour and transparency with the role shader on top. New setting `STYLE["occluders"]` (and an Opacities choice in the dialog, parameter `occluders`): `"exported"` uses the viewer's opacities, `"recompute"` casts rays from the focus to the Blender camera (`scene.ray_cast`) and applies the viewer's formula (alphaMin, alphaMax, gamma, scope, far weight, layers, tiers by class, floors, caps); move the camera in Blender, set `SCENE["keep_camera"] = True` and run again. "Focus in front" is mapped: the focus is rendered alone in a second scene and composited over the picture. The camera fix for a GLB/Bonsai mix-up now compares the model bounds, so an off-centre camera target is no longer moved. Tests: the formula against the viewer's code with shared fixtures; `tools/blender_check.py` on Blender 4.2 and 5.3 (colour error, opacities, Jaccard, glass, focus in front). Manual 6.4.
- **Export to Blender.** **Export to Blender...** in the Presets drawer (on each preset, and for the current view) writes one self-contained Python script for Blender 4.2 LTS to 5.x that rebuilds the style: engine and samples, world, colour management, one material per class and role (solid, ghost, radiograph, MRI, glow), Freestyle edges, tints, focus, context and hidden elements, a section or peel as a shader clip node group, the camera (Y up to Z up), AO, depth of field, bloom as a compositor Glare, vignette and resolution. The settings sit as Python dicts at the top, and a second run replaces what the first made. Elements are found by GlobalId (Bonsai, custom property or object name of a GLB). What does not map (animation, fog, per-frame ghost opacity) is listed in the header and when the script runs. The dialog offers the style, what goes in, Bonsai or GLB, EEVEE or Cycles, Download and Copy. New operator `view.exportBlender` (palette, CLI, MCP, script `export`): `xray run view.exportBlender --param preset=focus-glow --out look.py model.ifc`. Checked in real Blender with `tools/blender_check.py`. Manual 6.4, D.

## v44 - 2026-12-05

- **The 3D pictures and PNG files from the command line.** `xray run issues.overhead --render` and `xray batch --render` start a headless Chromium once (Playwright, optional: `npm i -D playwright && npx playwright install chromium`; without it exit code 2 and that line, nothing written), open the viewer, load the model from disk and draw the pictures with the viewer's own export code. The HTML gets the 3D area picture (and with `shots=true` a picture per issue, `shotLimit` 60), and next to each file come `<name>-3d.png` (the area picture, the numbered pins burned in), `<name>-split.png` (the plan and the 3D side by side, the pins in both, a title strip and the legend once) and `<name>-shots/<n>.png`. The `index.html` of a `splitBy` or a batch shows a thumbnail of each split picture. New parameters `render`, `png`, `width` and `height` (default 1600 x 1000), `scale` (1 or 2), `shots`, `shotLimit`, also per job of a job file; `--viewer FILE` names the viewer page (default: the bundle made by `npm run bundle`, else a dev server `xray` starts itself). The model is opened once per command: the process plant, four levels in glow, takes about 30 s without a GPU. Manual 32.4a, 15.

- **Plan & split has its own button in the tool strip, and the overhead bar is tidy.** The plan of the issue pins and the split screen open from a **Plan & split** tool (key `O`: Plan only, Split with 3D, Close the plan) instead of the Issues ⋯ menu. The overhead bar keeps the region, Split, Fit, Close and a gear; the filter, grid, units, cells, look, area tools, table columns and the SVG and HTML exports with their options are in the gear panel, in two groups (View, Export).
- **The gear also takes a subset and a split.** In Export, an "Only issues where" query and a "Split by" choice (level, unit, type, priority, status) export through `issues.overhead` (one zip with an index for a split).
- **One legend in the split screen.** The 3D pane keeps its legend; the plan hides its own while the split is on.
- **Issue details can dock in the right sidebar.** A pin button in the issue details moves them to a new **Issue** tab, so the Issues tree stays open for navigation. Selecting an issue in the tree, the plan, a 3D pin or the split shows it there. The choice is remembered; a phone keeps the bottom sheet.

- **Field packs from the command line, and from a script.** `issues.overhead` takes a subset of the issues: `where` (the issue query: Type, Status, Priority,
  Level, unit, `Set.Prop`), `near` with `radius` (metres in plan; an issue like `#12`, an element tag or GlobalId, or a point `x,y,z`) and `sameLevel`, and a region
  `bbox:x0,y0,x1,y1`; `title` and a `fileName` template; and `splitBy` (level, unit, part, type, priority, status or a property) writes one file per value, named
  `<model>-<value>-<look>.html`, with an `index.html` that links them with the counts (in the viewer: one zip). New operator `issues.overheadBatch` runs a job list
  from one load: `xray batch jobs.json --issues list.json --out packs/ model.ifc`. `--issues` now also takes a CSV or JSON issue list in the import format and
  imports it on the fly (summary on standard error, `--issues-param` for the import options), so "load a list, render subsets" is one command. In the animation
  script the new `export issues.overhead(format = "html", where = "Priority = 'High'", splitBy = "level")` downloads the files (an export operator runs from a script
  only with `export`; `run` still takes read and view operators only, and nothing stored changes). Manual 32.4a, 23A.3, 15, 36. The 3D pictures need `--render` (next entry).

## v43 - 2026-12-05

- **The overhead export can be made in a chosen look: ghost, x-ray, glow, cutaway.** A **Look** choice in the Overhead view (and `look` on
  `issues.overhead`, with `cut` for the cutaway height) restyles the plan in the dialog, the SVG, the HTML and the GPS page: ghost (pale
  translucent shapes, the issues' elements solid), x-ray (dark, outlines that build up where elements overlap), glow (dark, dim, the issues'
  elements and pins glow through an SVG blur drawn inside the file) and cutaway (only what starts below the highest issue plus 1.5 m).
  Pins, legend, scale bar and north arrow stay readable on the dark looks. The 3D pictures of the HTML are rendered in the same display mode
  with the issues' elements in focus, after which your mode, settings, selection and camera are put back. Current (the default) keeps today's
  behaviour: the mode you are in.
- **Script a round of the issues, in the 3D view, the overhead plan or the split screen.** The animation script has statements for issues:
  `repeat for each issue in issues where "Type = 'Inspection'" in order of nearest|priority|number` (`it` is the issue: `the title of it`, `the type of it`,
  `the status of it`, `the number of it`), `walk to issue it [at 1.4 metres per second | over N seconds]`, `fly to issue it`, `examine issue it for N seconds`,
  `set status of issue it to "Closed"` and `complete issue it`. An inspector marker (a dot with its heading) walks a straight line on the plan and leaves a
  fading trail while the 3D camera follows at eye height; the plan keeps it in view and in the split both panes move together. Examining rings and pulses the
  pin in both panes and shows a caption; statuses are **simulated**: the pin takes the colour of the status (closed green with a tick), a counter reads
  "Closed 12 / 58", and everything is as it was when the script ends or is stopped; nothing is written to the issues, the ledger or a file. A walk is sped up to
  at most 12 seconds unless `at` or `over` says exactly. A script that uses them shows the pins by itself. Two examples: **Inspection round** and **Punch
  close-out**. Manual 23A.6, 23.3 and 15.4a; grammar section 3.3.
  Also: `in order of route` (level by level, nearest neighbour plus 2-opt, via the nearest stair, with the walking distance and time), `log "..."` and quiet
  automatic `[script]` console lines with a round summary, `add`/`subtract`, `else if`, `the elapsed time` and `the walked distance`, `speed up N times` and
  an automatic fit of long rounds to about 100 seconds. **Issues > ⋯ > Load sample issues** (operator `issues.loadSample`) adds a varied sample set for the
  process plant (now 81 issues on four levels) and a new one for the FZK-Haus (28 issues, anchored by GlobalId); the example **Walk the issues (route by level)**
  uses them. While a round plays the 3D camera chases from behind and above the walker (eased, scaled to the model, framing the issue while it is examined) and the
  live plan is cut at the level being walked (only that level's elements, pins of other levels dimmed, view fitted to the level and the walker, logged as `plan cut:`). In buildings the 3D view is cut at the level too (section box, top at the next storey's floor, `3d cut:` in the log); `cut levels on|off|auto`
  chooses, and the section box is restored at the end or on Stop.
- **The classification rules now read a process plant by design intent.** Scored against the Process-Plant truth (2,957 elements), the rules were
  right for 81.3 % of the elements (PIP 70 %, INS 52 %, STR 91 %) because several kinds the reworked plant added had no rule or a wrong one. Now:
  pipe insulation with a line number is piping by the line's service (it was architectural roofing); flange stud bolts follow their line and
  anchor bolts are structural connections (STR/BRC); a junction box of an instrument loop is INS/NET, a plain one stays ELE/WIR; hydrants
  and fire water mains, fittings and valves are FPR/STP (standpipes and hose), a fire monitor is FPR/EXT, sprinkler heads stay SPR; a pipe item
  with only a line number takes the service code of the line (cooling water, steam, condensate, fuel gas and air are PIP/UTL, fire water
  FPR/STP, the rest PIP/PRC) and a word such as "drain" in its name no longer makes it plumbing in a plant; a concrete bund wall is a cast
  containment wall (CIV/FND), its floor is paving, its sump drainage, an earth bund stays earthwork; a tank ring wall is an equipment
  foundation; a compressor coupling guard goes with the pump or compressor; a fan in a process facility is process equipment; an unhinted pipe
  item in a plant is PIP/PRC at low confidence. The shipped schema's descriptions of FPR/STP, CIV/FND, PIP/PRC and PIP/UTL say so. Result: 99.6 %
  discipline, 99.5 % sub-discipline and division (PIP 100 %, INS 100 %, STR 100 %, CIV 100 %, FPR 93 %: the fire pump's baseplate, coupling
  guard and motor carry no word that says fire). **This is circular**: the rules were written against this plant. On the independent water
  works they score 66.5 % (66.6 % before). The Process-Plant truth file also changed: the 67 flange bolt sets on utility and fire water lines were
  labelled PIP/PRC against the file's own rule that fittings follow their line; the generator and the file now agree.
- **The truth bench runs without the machine-learning libraries.** `bench/real-classify-truth.mjs` skips a model arm whose library is missing and
  still scores `rules` and `majority` (they never needed it); the recorded Process-Plant table says which rows are from the first version of the
  sample (the model rows were not re-run, no onnxruntime or transformers install in that session).
- **A rules-only run no longer shows a red error.** The line "No decision model is set, so elements without a final rule were not classified" and a
  repeat of the counts were painted as a failure; it is now a plain note under the header line.
- **The classification tours follow the current tab.** Tours 18A and 18B found the facets in a folder that is now inside **Settings…**, the
  Group by presets in a popover, and the Concrete switch in its own tool; they were rewritten to click those. Tour 18 has the new counts.
  Manual: the process-plant counts of chapter 18 and the Colour by list of chapter 18A (it also offers Source file).
- **The overhead plan and the 3D view side by side, with the pins grouped.** **Split with 3D** (in the overhead bar, in **Issues > ⋯**, in the
  palette, and as the operator `issues.split {on, ratio}`) docks the plan beside the live 3D view, left and right or top and bottom on a phone, with a
  draggable divider whose share is remembered. The pins are the same in both panes; selecting one anywhere (plan, 3D, the Issues list) rings and
  pulses it in both, flies the 3D camera to the topic's viewpoint or frames its element or pin, and centres the plan on it. Hovering a pin in one pane
  marks it in the other. The 3D camera shows on the plan as a glyph with its view cone; Alt-click on the plan (or **Look from here**) puts the camera
  there at eye height looking at the issue. Pins that overlap now merge into count bubbles, split by colour, on the plan and in the 3D view (one
  clustering module shared with the exported page); tap a bubble to zoom to its members or list them; the selected pin is never in one.
- **The overhead HTML can carry a 3D picture.** **HTML options**: a render of the region (3/4 view framed on it, or the current view) beside the plan
  with the pins as an SVG over it, highlighted together with the plan and the table; and, off by default, a 3D shot per issue with Back to the area, Previous
  and Next. About 1.5 MB for the area picture and under about 4 MB with a shot per issue (the quality is lowered to fit; the dialog estimates it).
  The pictures show the model and pin numbers only. The command line has no renderer and skips them.

## v42 - 2026-12-05

- **Automatic partitions find the units of a real plant again.** The reworked Process-Plant (2,462 elements, a ring main, roads, trays, a column, a
  tank farm, a compressor, a control building) came out as one building with no unit: the profile followed the one IfcBuilding, the tag prefix
  met 71 tag families, and the XY clusters were one connected mass. Now the profile is read from the content (process equipment and pipe runs against
  walls and doors), so a plant with a control room stays a plant and FZK-Haus and the Building samples stay buildings. XY clusters seed on equipment,
  structure, foundations and buildings only; pipes, fittings, valves, trays, roads, kerbs, paving, fences and the ring main are attached afterwards
  to the unit they lie in, a pipe rack (a long thin chain of steel) and the runs that span units become **Interconnecting**, and what is far from every
  unit is **Site / utilities**. When the plant is packed tighter than the gap, the gap is lowered until it falls into a few units. Units are named
  for what they hold: Column area (T-401), Tank farm, Compressor, Control building, Pump and exchanger area. The tag prefix now also reads the
  unit number of equipment tags (P-101A is unit 1, LIC-4001 unit 4) and proposes it, to be confirmed as before. Process-Plant: 6 units, the rack
  and the site; full compute 16 ms warm (46 ms the first time) and the slowest slice under 10 ms; synth5k 15 ms.
- **The overhead plan is the model seen from above, and the GPS page walks with you.** Each element is drawn as its outline (the convex hull
  of its vertices, at most 24 points: tanks are discs, pipes thin strips) in its own colour, lighter the higher its top, painted from low to
  high, with paving at grade very pale; in the viewer, the SVG, the HTML and `xray run issues.overhead`. Process-Plant HTML: 148 KB before,
  247 KB after. The GPS page gets a compass rose that follows the device heading, **Heading up** (north up stays the default), an arrow for
  the direction you are walking with a trail of your last 30 positions (memory only), a turn hint to the selected issue ("Turn 40° right",
  "Straight ahead", "Behind you"), and count bubbles where pins overlap (tap to zoom in or list). **Removed: the satellite and street
  basemap** (the export dialog option and the `basemap` parameter of `issues.overhead`, with its tile code and tests): the page now makes
  no network request at all, and its security policy allows none.
- **Overhead HTML with GPS:** the first position after You are here zooms the map to show you and the plan together (within 500 m),
  and the "compass was not allowed" notice only shows on touch devices.
- **Glow mode keeps its depth.** The walls, slabs and beams in front of the selection keep their faint ghost fill and now also get thin
  silhouette and crease lines in a cool neutral: a light blue tint over a mid or dark fill, a dark slate over a light one. The lines are
  crisp within a few metres of the selection and fade far away (setting `Occluder edges`: `off`, `faint`, `strong`; `strong` is bolder and
  about 2 px wide; Glow uses `faint`, other modes `off`). The part of the selection behind such a part glows at 60 %, and its
  outline is drawn dashed on top of the halo (`Hidden outline`: `dashed`, `dim` at 40 %, `off`; Glow uses `dashed`), like a hidden line in a
  drawing. Both settings are in the Edge glow folder for every x-ray mode and are saved with views, links and presets
  (`cinematic.occEdges`, `cinematic.hiddenOutline`). One extra depth-only pass over the occluders runs while the hidden outline is on.

- **The Process-Plant sample looks like a plant.** Vessels, exchangers, pumps and valves are built from real parts (2:1 dished heads, skirts and
  saddles, flanged nozzles, baseplate, coupling guard and motor, bonnet and handwheel or actuator), pipes have long-radius bends, stud-bolted
  flanges every 3 m, insulation on hot lines and shoes and guides on the rack. New in the sample: a distillation column with three platforms and
  caged ladders, a reboiler, an overhead air cooler with fans on the rack top, a reflux drum with pumps, two storage tanks in a bund, a compressor
  under a shelter, a fire water ring main with hydrants and monitors, eye-wash stations, lighting poles, roads and kerbs, a fence, cable
  trays on two branches, instrument tags (FT, PT, TT, LT, LIC, FV) and ISO line numbers as properties. It has 2,957 elements (was 1,294) and the
  model file is 10.0 MB (was 4.1 MB). The sample now sits at a fictional location on open farmland in UTM zone 14N, turned 12 degrees from grid
  north (IfcMapConversion, IfcProjectedCRS, IfcSite latitude and longitude), so the map, the satellite basemap and the overhead GPS features
  work on it out of the box. Its punch list was regenerated for the new tags.

- **The Process-Plant sample is piped everywhere.** The parts the first rework left out now have lines: the column product line to the storage tanks
  (isolation valves at each tank, FT and FV), the compressor suction and discharge lines (check and isolation valves, a relief valve to the flare
  header, discharge to the rack and the battery limit), tank inlets, outlets, vents and drains with transfer pumps P-501A/B outside the bund, and a
  fire water pump house (electric, diesel and jockey pumps, a water tank, a header that feeds the ring main). 60 pipe runs, 81 valves, 10 battery-limit
  tie-ins. The self-checks (no loose pipe ends, no overlaps over 30 mm, supports at most 6 m apart) pass. Elements: 2,462 to 2,957. The GLB is 10.0 MB
  (the converter runs with angular deflection 0.9; flange joints are one disc each).

## v41 - 2026-12-04

- **GPS and map in the overhead HTML.** For a model with a location (IfcSite, IfcMapConversion, or a map location set by hand) the HTML export
  can embed the transform and each issue's latitude and longitude: "You are here" (device position and accuracy on the plan, a compass cone,
  Follow me), distance and bearing to a selected issue with an arrow, Next nearest open issue, a Directions link per issue (geo: on Android,
  Apple Maps on iOS), and "I'm at this pin" calibration for one or two pins. An optional basemap (Esri or OpenStreetMap, off by default) puts
  map tiles under the plan; they are fetched from the provider, which says so in the dialog and the file. The position never leaves the page
  (CSP, no requests but the tiles). Operator `issues.overhead` gets `gps` and `basemap`. Headless runs now carry IfcSite and IfcMapConversion.

## v40 - 2026-12-04

- **The issue import has a published format, `xray-issue-import/1`.** A JSON Schema (draft 2020-12, `public/schemas/`), canonical column and key
  names, `Set.Prop` property columns, and a guide (`docs-features/issue-import.md`, manual 15.3a). A JSON file that declares the format is
  checked before import: problems are listed with JSON pointer and row, bad issues are left out, the console summary counts them. Older files
  import as before. The Import dialog has **Format and schema...**, **Download schema** and **Download CSV template**; the punch list is also
  a JSON sample; `xray run issues.importSchema --param format=json-schema --out schema.json` writes the schema.
- **The Issues list is a collapsible tree.** Groups (Level › Type by default; also Status, Priority, unit, part, cell, zone, system, any
  property, Assignee when you allow it) nest up to 3 levels with a count and an eye that hides or shows their pins; each issue is one
  line (pin number, type dot, title, status, priority, distance). Arrow keys, Home/End, Space, type-ahead, Ctrl/Shift pick, and a row
  menu (Open, Frame pin, Select anchored element, Set type, Set status, Find related…, Delete). The header is one row: search, Filter,
  "+" (New issue, Quick create, Bulk create, Import) and "⋯" (Templates, Partitions, exports, selections, Clear all). Long lists
  scroll in a window; rows are 40 px on a phone. The grouping and the closed groups are remembered per browser.
- **Element menu for issues.** Right-click an element in the model tree, the By classification tree or the 3D view (long press in the tree on
  a phone; the ContextMenu key or Shift+F10 on the focused row) to make an issue on it: New issue on this element... opens the quick form
  filled in, New issue > RFI / Punch / Inspection / Work order (or one of your types) creates it at once, anchored, and opens it, and
  Issues on this element filters the list and the pins. A storey, class or group row offers one issue on each element and the issues of
  the group; with several rows selected the menu acts on the selection. The same is the operator `issues.createOn`, also from the
  command line: `xray run issues.createOn --param globalIds=<GlobalId> --param type=Inspection model.ifc --out issues.bcf`.
- **Find related issues.** "All inspections on the same level as ABC-123": in an issue, Find related… picks the types and the
  relation (same level, unit, part, cell, or within N m, in 3D or in plan) and filters the list and the pins; distance searches list
  the nearest first with the distance and draw a ring around the reference. The query language gains `sameLevel('ABC-123')`,
  `same('ABC-123', 'unit')`, `distance('#12') <= 10` and `planDistance(...)`; the reference is an external id, a pin number, a title,
  or an element tag, name or GlobalId. The search bar understands "inspections same level as ABC-123" and "RFI within 5 m of #12",
  and `xray run issues.related` does the same on the command line.
- **Overhead view of the issues.** Issues > ⋯ > Overhead view... (also in the palette) shows the pins on a plan seen from above, north up,
  over light-grey footprints of the model, with grid axes, unit and cell outlines, a legend, scale bar and north arrow. Pick the whole
  model, a level, a partition cell, the section box, or drag a rectangle; "Apply current filter" uses the Issues filter and pin rules.
  Export SVG gives a standalone picture with a title block; Export HTML gives one offline file with the picture and a sortable table
  (hover a row to mark its pin, click a pin to jump to its row). Private properties and names of people are left out. The same is the
  operator `issues.overhead` (`xray run issues.overhead --param region=level:Grade --param format=html model.ifc --issues x.bcfzip
  --out plan.html`). Works on a phone with pinch and drag.
- **Fixed:** on macOS and Linux a right drag in the 3D view (which pans) selected the element under the pointer and opened its menu;
  the menu now opens when the right button is released without moving.
- **Fixed:** importing a list in which some rows had no place gave those issues pin numbers already used by placed ones.

## v39 - 2026-12-03

- **Field issues.** Issues have a type (RFI, punch, inspection, work order, or your own), a level, and property sets you define with
  templates (for example Field: Specialty, Area, Crew, Due). Filter the Issues list by type, status, level, specialty, area or any
  property, group it, save a filter as an issue set (shown under Sets), and export the filtered list as CSV. Pins can be coloured by
  type or by any property, with a legend that hides a group; filtered-out pins hide or dim. Quick create makes one issue; Bulk create
  makes one per selected element, anchored to it. Level and properties survive a BCF export and re-open.
- **Import a list of issues** from CSV or JSON (up to 20,000 rows). Columns are matched automatically. Rows are anchored to elements
  by an engineering tag even when you do not know which property holds it: the viewer finds the properties that match, ranks them and
  asks you to confirm; it also searches the whole IFC file, so tags in custom property sets are found. Rows that match no element
  fall back to x, y, z or to latitude and longitude on a geo-referenced model; the rest come in unplaced. Importing the same file
  again updates the issues instead of adding copies. Each import prints a summary to the browser console (counts per outcome and a
  table of the rows that did not match); no names or private values are logged.
- **Smaller and lighter.** The single-file viewer is 7.7 MB instead of 12 MB. A model you switch away from releases its caches.
- **Where an issue is, beyond storeys.** Issues and elements get a location path from the file's own structure (storeys, bridge,
  road and railway parts, zones, systems, grids, an alignment's chainage) and, where the file says nothing, from the model itself:
  a unit from the engineering tag prefix (you confirm which part of the tag), elevation bands such as decks and rack tiers, and
  clusters of equipment in plan (a pipe rack does not merge the plant into one). Partitions… in the Issues panel shows every scheme
  with its coverage; cells can be renamed and keep their name through re-runs. Unit, part, cell, zone, system and facility are
  filters, groups and pin colours for issues, and columns for criteria sets. Worked out the first time they are needed, not on load.
- **Operators and the xray command line.** Commands now share one registry with typed parameters: the palette greys out a command
  that cannot run and says why. `xray ops list` and `xray run <operator> --param name=value model.ifc` run them without the viewer,
  for example `xray run issues.import --param file=punch.csv --param tagProp=auto model.ifc --out issues.bcf`. An agent connected
  over MCP can list and run them (export and destructive ones only after you allow it on the agent chip), and scripts can call read
  and view operators with `run`.
- **Storey heights fixed** for files whose storeys state no elevation (the height was read from the wrong axis and unit).
- **Issue details you can edit.** Type sits next to Status and Priority, the description is editable, and every property set of
  an issue is shown as key : value rows: edit a value, add or remove properties and sets, mark a property private. Pick several
  issues (Ctrl or Shift click) to set a property on all of them. Each list row shows the issue's type with its pin colour.
- **Colour and hide pins.** A Pins row is always visible: colour by type, status, level, location or any property; click a legend
  entry to hide that group, Shift-click to show only it. Pins below 200 keep their numbers and take the colour; scripts can do the
  same: `run issues.pinsColour(by = "Type")`, `run issues.pinsHide(where = "Type = 'RFI'")`, `run issues.pinsOnly(where = "...")`.
- **BCF zips carry the project.** Property templates, issue types, issue sets and partitions (renamed cells, the confirmed tag
  prefix) travel in every exported BCF zip and are merged when you open one. Private properties leave only when you tick "Include
  private properties".
- **More operators.** 51 in all, 19 of them on the command line without the viewer: quantities, distance, model and issue
  summaries, rule-based classification, set and classification exports. A new manual chapter lists them all.
- **Samples rebuilt.** A new sample, Bridge (IFC 4.3), and two sample issue lists in the Import issues dialog (a process-plant punch
  list and a bridge inspection).

## v38 - 2026-12-02

- **Check one element at a time.** The review walk has a new Show option, By element: one card per element lists its classification
  and every facet (trade, placement, load-bearing, material, phase, orientation) with the answer, confidence, source and who said
  what. Rows that need a look are highlighted; the rest are dimmed. Accept card takes the whole element; you can change any row
  first. An element counts as verified when its classification is committed and no row is in doubt. On a phone the automatic rows
  fold into one line.
- **When the model's own data disagrees.** The viewer now reads the author's classification references (Uniclass 2015, OmniClass,
  MasterFormat) and their own properties such as IsExternal and LoadBearing, and compares them with its own answer. A disagreement
  marks the row for review and is written as Conflict, AuthorValue and AuthorSource fields in the facet's property set. The author's
  properties are never changed. A new report, IFC property conflicts, lists them by question with counts and a CSV.
- **Answer mode.** In Settings: First reliable source (as before) or Consensus of the sources (every source votes;
  agreeing sources raise the confidence, and strong disagreement needs review). It is saved in the ledger and used by a re-derive.

## v37 - 2026-12-01

- **A tidier Classification tab.** Classify all, Classify selection and a one-line status sit at the top, with Settings… and one
  Export… menu next to them. Before the first run the tab says what Classify all will do. The selected element's classification,
  facets and override are in one place. Results are a three-column list (element, code, confidence with its source) that scrolls on
  its own. Provider, what to send, schema, run options, facets, calibration and Clear results / Clear cache are under Settings,
  collapsed. Nothing was removed.
- **Concrete is its own experimental tool.** Concrete sets, element id matching and the rebar mapping export and import moved out of
  classification into a Concrete tool in the tool strip, marked experimental. Concrete sets are now off by default: turn on "Work out
  concrete sets" in the tool to get them.
- **Group by in one line.** In the tree's By classification view, Group by is one button showing the path (Phase › Trade › IFC class);
  it opens presets and a list of levels you can reorder, add and remove, by mouse or keyboard, as a sheet on a phone. Text in the
  sidebar's inputs and drop-downs is readable again (it was dark on dark). An empty tree points to the Classification tab.

## v36 - 2026-12-01

- **An AI agent can drive the viewer, and you watch it happen.** `xray-mcp` is an MCP server for Claude Code, Claude Desktop and other
  MCP clients (setup: web/docs-features/agent-mcp.md). It opens the viewer in your browser; the agent reads the model, runs queries,
  plays animation scripts and proposes issues. Each step shows a caption, an "Agent connected · Stop" chip sits top right, and a click
  or scroll in the model view stops the agent and gives you control back. Screenshots for the agent are off until you tick "Allow
  screenshots". Design: docs/design/agent-mcp.md.
- **Issues proposed by an agent wait for you.** The Issues tab shows "Proposed by agent (N)" with Accept and Discard (and Accept all /
  Discard all). An accepted proposal becomes a draft issue labelled `agent`; pending ones stay out of BCF and other exports. At most 10
  a minute and 25 waiting; a repeated proposal returns the existing one.

- **`contains` works in script criteria.** `select where name contains "xd"` used to fail with "CONTAINS needs a text in quotes"; it now
  matches like in the search bar. A one-line `if … then` with `param` or `use` is now an error, as the grammar always said.
- **The script grammar and the query reference are complete.** Summaries (`count … by`), `contains`, column shortcuts (`guid`, `trade`,
  bare property names) and number forms are documented; the reserved-word and stop-word lists match the code. Tests now fail when the
  grammar has a rule defined twice or never, or the parser has a statement the grammar does not cover.

## v35 - 2026-11-30

- **Classification from the command line.** `xray-classify run model.ifc --config cfg.yaml -o review.xrc.json` classifies without the viewer
  (rules; a JEV endpoint with its key from `XRAY_JEV_KEY`) and writes a review package with the config hash and the id resolution. Two runs give
  the same bytes, and the results equal the viewer's. `xray-classify apply` applies decisions files (`.xrd.json`) to a package or an IFC and
  reports applied, stale and unknown; `inspect` and `stats` summarise a package. In the viewer the Classification drawer can **Open review
  package…** (the proposals go through the review walk) and **Export decisions**. Reviewer names go into a decisions file only when you opt in.
- **Settings → Configuration.** Load a config file (or a folder, or drop it), save the current settings as JSON or YAML, reset to the defaults,
  and see the loaded name, short hash and whether anything changed since. Loading applies classification, review, cleanup, 4D, keymap, ids and
  the viewer's look, and lists what it skipped. Load and save are also in the command palette.
- **Terminal review.** `xray-classify review results.xrc.json -o decisions.xrd.json` walks the proposals one per screen in plain text (works over
  SSH): `y` accept, `1`-`3` an alternative, `e` type a code, `u` unsure, `a` accept all like this, `s` skip, `b` back, `o` a viewer link, `q` quit.
  The decisions file is written after every answer, so you can stop and resume.
- **Config files.** One file, JSON or YAML, for classification, concrete, review, IFC save, 4D, cleanup, viewer and ids, layered over the defaults
  and hashed, so a run can say exactly which settings made it. Keys and tokens are refused, never saved. `xray-config` checks, prints (with where
  each value came from), hashes, diffs and converts them.
- **Ledger replay.** Ledger events now carry the config hash. `xray-replay ledger.jsonl model.ifc --mode reapply|rederive` checks the hash chain,
  then re-applies the events or re-derives the classification and the ids and reports what is the same and what differs.
- **Rebar mapping, kept.** The status from Import rebar mapping is now saved per element and comes back after a reload, marked stale where the
  model changed; a returned IFC is read in pieces, so a large one no longer has to fit in memory as text.
- **The viewer draws only when something changed.** An idle page used to redraw every frame; on a slow graphics path (software GL) that was
  640 ms a frame and keys were handled up to half a second late. Now an idle frame costs 17 ms there. `?render=always` keeps the old loop.
- **Typing in the model tree** no longer splits a word when the page is slow.
- **Element ids and the rebar mapping round trip.** Every concrete element can now carry a spatial id, `XR_Identity.Uid` (`XR1-...`): a hash
  of its box in IFC project coordinates, rounded to a setting you choose (**Id resolution (mm)**, default 10, saved as `identity.resolution`;
  changing it changes every id and the viewer says so). A shape key tells "same place, different shape" (stale). Elements that share a box get
  `-<shape>` after the id; true duplicates are numbered and flagged. Save IFC has **Include element ids** (and now also writes the concrete sets
  with the facets). **Export for rebar mapping…** (Classification tab, Facets) writes the IFC with ids and the concrete sets plus
  `<name>.xray-concrete.json`, after pre-export checks. **Import rebar mapping…** reads a returned IFC (a `Reference` property or rebar members) or a
  `Uid,DetailRef,ExportId` CSV and shows coverage: mapped, unmapped, stale, conflict, orphan, intentionally none, by level and role, with
  select and colour. Export and import are ledger events. See manual 18B.2.
- **Fly-through keyframes and the section box survive Add model and Remove.** The keyframes were stored under the model's identity key, which a
  re-federation changes, so the Fly-through list came back empty. They are now carried to the new key, moved for the change of the origin
  shift like saved views; the section box stays too (same place in the model).
- **Help text for the review package buttons.** "Open review package…" and "Export decisions" in the classify panel now show help when
  hovered, instead of nothing.

## v34 - 2026-11-29

- **Activity ledger.** The viewer now keeps a diary of what was done to the open model set: the files (each with its sha256, shown in
  the tooltip of the Models list), settings changes, classification and facet runs, every decision of the review walk, cleanup, issues,
  views, 4D links and plans, Save IFC and the cleaned copy. **Export ledger…** (review walk History tab, Classification tab, the new **⋯**
  menu of the Models list) saves it as `*.xray-ledger.jsonl` (`xray-activity-ledger/1`), the whole session or the classification events
  only; each line carries the sha256 of the line before, so an edited or removed line is found with its line number. Reviewer names
  only with the box ticked; never keys, tokens, pictures or `data:` URLs. **Replay ledger…** applies a ledger to the open files
  (re-apply mode): files are checked by sha256, a changed file can be replayed as a revision (changed and gone elements are reported
  and not applied, re-keyed ones are found again by signature), and the report compares the final decisions with the ledger's last commit
  or save. On the same files a replay and Save IFC give the same file. The manifest now carries the ledger's event count and head hash.
  Re-derive mode and the `xray-replay` command line are not built yet. See chapter 18C.
- **Add model and the Models list.** Add IFC files to the open model (button at the top of the Model tab, **Add IFC model...** in the
  Open model folder, `Shift`-drop, or the "Add to the open model?" card). The open files and the new ones are joined again; camera,
  selection, hides and pins, sets, views, issues, review decisions and x-ray settings stay. The Model tab lists each file with its
  element count and schema, an eye (a hide layer apart from your hides), a colour swatch and Remove. **Colour by: Source file** is new;
  the hover card and Properties name the file. A warning names a file that is far from the others or has another length unit or map
  conversion (nothing is moved). Saved views and share links record the file names and say when the set differs.

- **Add to selection** (top bar button, `Shift+A`, command palette): a sticky mode for picking many elements. While it is on, a click or
  a tap toggles the element, a click on empty space keeps the selection, a selection box adds, and a click on a Model tree row or a
  search result toggles. `Shift`- and `Ctrl`-click work as before. A chip "Add · N selected · Clear · Done" shows under the top bar;
  `Esc` leaves the mode first. The mode is per session: off at start, not saved, not in share links.
- A stored decision that was made on a measured shape now waits ("checking") until the geometry signatures of the model exist, instead
  of applying first; it is never applied unchecked. Once they exist it applies, or is stale if the shape changed.

- Classification decisions stay with the element: each commit also writes decision events (time, action, GlobalId and file, element
  signature, codes before and after, schema) into a per-element store, so the structural model alone, a subset, one with an element added
  or the federated set find the earlier decisions and the walk skips them. The review log format is unchanged and old logs join the store
  when their model opens.
- A decision applies only while the element is unchanged (same comparison as the revision walk). A changed element's decision is "stale:
  review again" on the walk card and in the header count; it is never applied and never dropped.
- A saved IFC reopens with its `XR_Classification` and `XR_<Facet>` decisions recognised as certified (source file, saved time); a newer
  decision in this browser wins. The walk says "N decisions read from the file."
- Classification review walk: a **Review zoom** setting (Close, With surroundings as the default, Room, Storey; `Z` cycles it, `F` frames the
  current item again) keeps a small fitting in view with what it is fixed to. The card numbers the top candidates and `1` to `9` take one
  (`2` stays the runner-up); in Correct, typing filters the code list. `Esc` is safer: it leaves Correct or brings the focus back to the
  walk, and the walk closes with `Q` or a second `Esc` within 1.5 s.
- The review walk visits facet answers that need review (Trade, Placement, Material, Phase, Orientation, ClassRepair, the concrete sets) with
  the same keys; a **Show** list chooses Classification, Facets or Both. Decisions go into the review log (still
  `xray-classification-review/1`, with an optional `facetChanges` list and a `via` field) and make the facet result source `human`.
- **Export manifest...** next to Export review log saves `xray-classification-manifest/1` (JSON, or a Markdown summary): counts by source,
  code and confidence, review actions, a from-to table of corrections. A list of human corrections and the reviewer names are opt-in boxes.

## v33 - 2026-11-27

- The 4D film has a colour legend (the trades of the film and what active, built, removed, critical and behind or ahead look like)
  and a schedule strip along the bottom (bars by trade, critical work marked, milestones, a marker for the date). Both are in
  the video and the packed page, and each has a switch in the Film step and an `xray-4d --legend` / `--strip` option.
- The Film step has "Storyboard PDF": still frames of the film at weekly dates on landscape pages, each with its date, week and the
  work going on, and the legend on every page. `xray-4d storyboard` makes the same PDF from the command line.
- Classification: the decision model gains ModernBERT and DeBERTa-large zero-shot options and an `embed` mode (label prototypes with EmbeddingGemma, Bekko or Granite embeddings, `decisionMode` and `embedModel` settings), benchmarked in the classification guide; the default stays the DeBERTa-v3 xsmall NLI model.
- Fixes found by the manual tours: Esc leaves Walk mode when the keyboard focus is on a checkbox, button or slider (only a text
  field keeps the first Esc); a slow slider drag is one undo step for as long as the mouse button is held; the focus run now
  includes the IFC4 terminals at the ends of duct and pipe runs (air, sanitary, waste and fire-suppression terminals).
- Hiding the selection (`h`) also clears it, as the manual says; Ctrl or Shift+click in the penetrations table now adds the row's
  element to the viewer selection instead of replacing it.
- `xray-pack --camera` now wins over `--select`: the page opens at the camera you gave, with the elements selected, instead of flying to them.
- Fly-through cards: after a click on a card the keyboard stays on it, so Alt+Left and Alt+Right move it and Delete removes it.
- Esc stops a 4D film or fly-through that is playing or paused even when a slider (the date bar) still has the keyboard focus.
- A slider drag stays one undo step when a text field or the slider itself loses the keyboard focus during the drag.
- Revisions: the comparison ignores every `XR_` property (the viewer's own classification and facet results), so classifying the
  earlier model no longer marks all its elements as changed and the unchanged decisions carry over again.

## v32 - 2026-11-26

- Animation script: decisions and loops (`if ... then ... else`, `repeat while`, `repeat until`, `repeat with i from 1 to 10`),
  your own commands and functions (`on name ... end name`, `function name ... return ... end name`), conditions such as
  `there are class IfcDoor` and `the count of ...`, and the statements `show issues`, `hide drawings`,
  `fade new elements over 0.8 seconds`.
- Save IFC can write the classification facets: tick "Include classification facets" and every classified element gets its XR_Trade, XR_Placement, XR_Material, XR_Phase, XR_Orientation and XR_ClassRepair property sets in the saved file.
- The Model tab has a switch **Model tree** | **By classification**: the elements grouped by 1 to 4 levels of Phase, Discipline, Trade, Placement, Material, Orientation, Storey or IFC class, with counts, an amber needs-review share, eye toggles and **+set** on each row. Presets: Construction, Ownership, Envelope and Standard (UniFormat II, A > A10 > A1010, mapping in `classification/uniformat2.json`).
- Classify has **Colour by** (Discipline or any facet) with a legend whose rows isolate or hide a value, and **Confidence shading** that washes out the elements that need review.
- Every row of the classification tree and of the legend can be saved as a criteria set, for example `XR_Trade.Code = 'CONC' and XR_Phase.Code = 'FRAME'`.

- Concrete classification, steps 1 and 2: concrete elements get `XR_ConcreteGeometry` (measured volume, formwork, top and soffit area, local frame,
  length, width, thickness, section shape, named faces with contacts, supports), `XR_ConcreteElement` (structural role and a stable mark, pour
  group), `XR_ConcreteMethod`, `XR_ConcreteSpec` (strength class EN and ACI, exposure suggested for review, cover from `concrete-cover.json`) and
  `XR_ConcreteReinforcement` (type, scheme, ratio estimate). See classify.md, "Concrete".
- Queries: `contains` (`where XR_ConcreteSpec.ExposureClass contains 'XD'`) and the bare names `ConcreteElement`, `ConcreteMethod`.
- The 4D director has "Camera per floor" (Style): pick a saved view for a floor and the camera flies to it while the work lies on that floor (CLI: `xray-4d plan --zone-camera "Erdgeschoss=EG south"`).
- The 4D film has a "Finale" (Style): a slow dolly-in and a 90 degree orbit after the last work, with a "Complete" caption; the FZK-Haus sample uses it.
- Issue pins and drawings are hidden while a fly-through, script or 4D film plays or is recorded, and come back exactly as they were
  when it stops.
- The 4D tab has "Issues and drawings in the film" (Style) and fly-throughs have "Issues and drawings": tick them to keep the pins
  and drawings on screen during playback.
- The 4D film has a "Fade in (s)" setting: how long a new part takes to appear (auto, 0 for at once), also in the director script
  and on the xray-4d command line.
- The 4D director has "Each floor apart": the storeys move apart around the floor being built, that floor is in x-ray focus and
  named, and they close again before the work moves on.
- The FZK-Haus 4D sample shows its ground floor and roof storey built apart.
- Animation script: element properties in expressions (`the name of it`, `the storey of it`, `property "Pset_WallCommon.FireRating" of it`, `the names of class IfcWall`); text tests (`contains`, `is in`, `begins with`, `ends with`) and `&&`; lists and chunks (`item 2 of x`, `the number of words in x`, `sort items of x`, `repeat for each item v in x`); `exit repeat`, `next repeat`, `exit <handler>`; maths (`round`, `trunc`, `abs`, `min`, `max`, `sqrt`, `mod`, `div`, `^`, `pi`) and a seeded `random(n)` so the same script gives the same film.
- Animation script: `param name default value` declares a value shown in a Parameters form above Run in the Script tab (also `xray-4d render --param`, `xray-pack --script-param`, `window.__xrayScript.compile(text, { params })`), and `use "Name"` pulls in the handlers and functions of another saved script (`--use-dir` on the command line). Two new examples: "Label the fire-rated walls" and "One script, any floor". The ifc-4d-schedule skill checker takes `--param` and resolves `use` next to the script; `anim_write.py --as-param`.
- The 4D film builds temporary works: scaffold along the outer walls, falsework under slabs and formwork on concrete, from rules in
  the 4D configuration (`temporaryWorks`, edited in the Film step under "Temporary works"). They go up before the work they serve and
  come down after it, have their own layer and toggle, and are not part of the IFC model. `xray-4d plan` reads the rules
  (`--no-temporary-works` leaves them out). The FZK-Haus 4D sample has scaffold, props and formwork.
- Classification facets: besides the discipline, each element can now get a Trade (who builds it), a Placement (outside, inside or
  on the envelope, and load-bearing or not), a Material, a Phase (when it is built), an Orientation (measured from its shape: wall
  lying flat, door upside down, column on its side are flagged) and, for generic elements, a suggested better IFC class.
- The Classification tab has a Facets folder with a switch for each facet and the facet values of the selected element, which you can
  set by hand.
- The facets are written as properties named XR_Trade, XR_Placement and so on, so searches such as `count where Trade = 'CONC'` work;
  the CSV and JSON exports include them.

## v31 - 2026-11-26

- Walk collision holds in corners: sliding along one wall no longer carries you through the next, and a slanting approach stops
  at the same 0.3 m as a straight one.
- Point cloud alignment: Stop ICP answers much sooner (the work hands control back at least every 30 ms), and the button no
  longer jumps while the status text changes.
- The lit mode in the top bar comes back when the settings return to it, for example after switching x-ray off and on again.

## v30 - 2026-11-25

- The 4D tab is in three steps under the film bar: Map, Link and Film. Each step shows whether it is done or needs you, and
  the tab opens on the step you need next.
- The film bar shows how much of the schedule is linked. Activities that have nothing in the model can be marked "not
  modelled": they stop counting as gaps, and while one is under way the film says so on screen.
- The FZK-Haus 4D sample marks its 25 activities that have nothing in the model (earthworks, drainage, finishes and so on).
- Walk mode: double-click a spot to stand there at eye height (1.6 m by default); Alt and double-click enters Walk mode from
  anywhere. Page Up and Page Down go up or down a storey while you walk.
- Walk collision (off by default, in the Keyboard settings) stops you at walls; doors and ghosted parts let you through.
- This note: the first time you open a new version, the viewer shows what changed. "What's new" in the command palette
  shows it again.
- The manual covers the 4D steps, the new Walk mode features and this note.

## v29 - 2026-11-25

- The 4D tab has a film bar: Play, a date slider you can drag, Record, and Open as script.
- Open as script turns the 4D film into a script you can edit.
- Sample 4D models open at the top of the 4D tab, and the model link accepts the 4D workflow values.
- The manual covers the 4D film bar (chapters 24 and 27).

## v28 - 2026-11-24

- Camera navigation works like other BIM viewers by default: the wheel zooms to the cursor, the middle button pans, Shift and the
  middle button orbits, and orbiting turns around the point under the cursor.
- Double click flies to an element; middle double click shows the whole model.
- Walk mode: press Shift+W (or the gizmo button) to walk through the building with the keys, look around with the mouse, and change
  your eye height. Esc leaves Walk mode.
- A Game style is available in the Keyboard settings for people who prefer W, A, S, D movement.
- The model tree works from the keyboard: arrows, Home and End, type to find a row, Space or Enter to select.
- F6 and Shift+F6 move between the main regions of the page; Escape returns to the 3D view.
- The manual covers navigation, Walk mode and the keyboard (chapters 3 and 7, appendices A and B).

## v27 - 2026-11-24

- Views and Issues are two clear lists. The Views tab holds saved views and drawings together, with the filters All, With drawings,
  On sheets and In an issue. The Issues tab holds issues only, and each issue points at a view.
- A Draw on this view button and a sheets pane sit in the Views tab; on a phone the drawing toolbar moves the sidebar aside.
- Names of views, drawings and issues are the same everywhere in the interface.
- Sample PDF sheets are included with the sample models.
- The user manual is available as one page.

## v26 - 2026-11-21

- 4D tab: open a Primavera P6 schedule (.xer), link activities to model elements, review and accept the links, and see the result.
- Link elements to activities by level, trade or any query; the viewer suggests links and keeps your decisions between runs.
- Play the building being built by schedule date, scrub the date, and record the film as a video.
- Links can be saved into the IFC file (as an IfcWorkSchedule with tasks) and are read back when the model is opened again.
- A sample 4D schedule for the FZK-Haus house is in the sample projects menu.
- A camera director writes a ready-made film from a schedule: camera moves, captions, labels and focus on the active work.
- The animation script has statements for 4D: schedule dates, milestones, tint, explode, collapse, focus and section box.
- Label fields can show the running schedule: activity, percent and finish.
- The xray-4d command line tool does the same steps without the viewer, and an agent skill writes 4D links into an IFC.

## v25 - 2026-11-21

- Video export records a film frame by frame, so the result does not depend on how fast your computer draws (MP4, WebM or a zip
  of PNG pictures), with an options dialog.
- Packed pages can start a film by themselves.
- Captions, labels and the progress bar stay clear of the side panels, the tool strip and the status bar, and appear in recorded video.

## v24 - 2026-11-21

- Fly-through is rebuilt: keyframes are saved views with timing (constant speed or seconds per move, hold, ease, fade, caption),
  a timeline in the Views tab, a 3D path line, and several fly-throughs per model.
- Animation scripts: write a camera and visibility film in plain, HyperTalk-style sentences in a new Script tab, with live error
  messages, examples, saved scripts per model and .xrayanim files.
- A HUD layer draws captions, labels, a hover card, a progress bar, a compass and a scale bar over the view, with settings.
- A formal grammar and a step-by-step guide with recipes for animation scripts.

## v23 - 2026-11-20

- Fly-to has framing controls: how much room around the element, and the closest distance.
- The focus glow is calmer by default, and the glow and edge glow can pulse gently.

## v22 - 2026-11-19

- Save IFC from the viewer: your classification, review and cleanup results are written into a copy of the IFC file.
- Save a cleaned copy of the model without the elements you hid in cleanup; simplification tools and Save cleaned model (.glb).
- Revision walkthrough: compare a new revision with the old one, step through the changes, carry over your decisions, and make a report.
- The revision walk is a tab of the right sidebar.
- The right sidebar has Properties, Classification and Parameters tabs, and becomes a bottom sheet on a phone.
- Issue report as PDF or CSV, and raise issues straight from clash and clearance results.
- A map can be shown under the model.
- The AR / VR tool is always in the icon bar.
- 3D sketches and issues stay after a reload; clip planes can be undone and redone.
- A view mode that turns the section on is one undo step.
- Ending a review or revision walk keeps the camera where it was restored.
