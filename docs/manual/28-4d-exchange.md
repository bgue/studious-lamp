# 28. Exchanging 4D data

## 28.1 Files in, files out [P]

A planner wants to keep a setup for next week's schedule. A colleague wants to review links on another machine. A database
team wants every link in a table. The viewer keeps its work in the browser, which is private to that machine. To share
work, you need files.

### The idea

4D uses three kinds of JSON file. Two of them end in `.4d.json`, which is confusing, so here are all three side by side.

| File | What it holds | Written by | Read by |
| --- | --- | --- | --- |
| Configuration (`xray-4d-config/1`), for example `fzk-haus.4d.json` | what the schedule's codes mean, value translations, trade queries, split rules, activities marked not modelled, film style | **Export .4d.json** in Configure (Link step) | **Import .4d.json**, or drop it on the viewer; `xray-4d --config` |
| Link dataset (LinkML) | model and schedule references, activities, elements, assignments, links, ties | **Export JSON** (mapping; Film step, Import / Export), **Export links** (links; Link step) | **Import JSON**, **Import links**; `xray-4d --prior`, `--assignments` |
| 4D plan (`xray-4d-plan/1`), for example `build.4d.json` | per element: states over time, the time map, milestones | `xray-4d plan` | `xray-4d render`, `pack`, `script`, and packed pages (`xray-pack --plans`) |

A fourth file is small and separate: the **progress file** (`xray-progress/1`, `*.progress.json`) that chapter 27B describes. It holds the site progress
records (activity code or element GlobalId, Started, Installed or N %, a date, a note), written by the **Site progress** section and by the exported issue
pages, read by the same section and by `xray-4d --progress`. It is not part of the link dataset: records come from many hands and change daily, links do not.

The configuration is a recipe. The link dataset is the work you reviewed. The plan is a calculation from both, and you can
rebuild it at any time. Keep the first two; the third follows.

The 4D tab cannot open a plan file. It builds its own plan from the accepted links when you press **Play**, and keeps it in
memory. Plan files are for the command line and for packed pages.

### Try it

1. Choose **FZK-Haus 4D** in Sample Projects. Click the **Link** step. In **Configure**, press **Export .4d.json**. You get the configuration the
   sample was built with.
2. In the **Link** section of the same step, press **Export links**. You get a link dataset: schedule, activities, links, ties and unlinked lists.
3. Open the dataset in a text editor. Find a link: it has an id like `ln-A1200-build`, an activity, a role, a list of
   GlobalIds, a source, a confidence, reasons and a status.
4. Reload the page and choose **FZK-Haus** (the one without 4D). In the **Link** step, in **Schedule**, open the sample's `fzk-haus.xer`
   (it is in `web/public/samples` of the repository, with its twins `fzk-haus.mspdi.xml` and `fzk-haus.csv`, which hold the same
   schedule and give the same links). Then press **Import .4d.json** and **Import links** and pick your two files. The setup and the
   reviewed links come back.

### Rules for importing

- **Import links** replaces the links on screen and merges the dataset's assignments into the mapping tool.
- **Import JSON** in the **Import / Export** section of the Film step reads only the assignments of any such file. For the same element and
  attribute, the newer accepted record wins (by review time, else creation time). The older becomes superseded. Importing
  the same file twice changes nothing.
- A file that names a different model is merged with a warning. Check that it is the model you meant.
- Rows that do not fit the schema are skipped and counted.
- An older mapping-only export has no schedule block, or a marked placeholder; both read as no schedule.

### Keys keep the work

Records point at elements by their GlobalId and at activities by their activity ID (the P6 Activity ID, or the ID rule of the format, 28.1A). A new schedule file from next week, or a
re-exported IFC with the same GlobalIds, finds the same links. Changed activities keep their decisions; new activities
arrive unlinked. This is why you can run the linker every week without losing a month of review.

## 28.1A Schedule files: XER, Microsoft Project XML, CSV and IFC

The schedule comes in from four kinds of file. The viewer and `xray-4d` read the **content** of the file to tell them apart, so the
name does not matter. Each is turned into the same internal schedule: tasks with an **activity ID**, a name, dates, progress,
milestone and summary flags, predecessors and a data date. Only the activity ID needs care: it is the key of every link, so
**the same activity must keep the same ID when you export again**.

| Format | Activity ID (the key of the link) | Dates | Summaries (never build geometry) | Data date |
| --- | --- | --- | --- | --- |
| Primavera P6 `.xer` | `task_code` | early, target, late, actual, remaining | tasks of type WBS summary and the WBS tree | `last_recalc_date` |
| Microsoft Project XML `.xml` | the task custom field whose name is **Activity ID**, Activity Code, Task ID, Task Code or Act ID; else the **WBS** code if the codes of all tasks are filled in and different; else the **Outline Number** under the same condition; else the **UID**. A repeated ID is written `ID#UID` with a warning. | Start / Finish (early dates), baseline 0 (target dates), actual, early and late when present | tasks with the Summary flag; they also make the WBS path | `StatusDate` |
| CSV table | the `id` column; without one, the `name` column; a repeated one is written `ID#row` | `start`, `finish`, `actual start`, `actual finish`, `baseline start`, `baseline finish` | rows that other rows name in a `parent` column, or the type `summary` | a `Data date` row above the header; else the latest actual date; else none |
| IFC work schedule | the `Identification` of the `IfcTask`, else its name | `IfcTaskTime`: ScheduleStart/Finish, Early and Late, Actual, Completion, StatusTime | tasks with nested tasks (`IfcRelNests`) | the latest StatusTime, else the creation date of the `IfcWorkSchedule` |

**Microsoft Project XML** is the file that Project writes with *File, Save As, XML* (MSPDI). Other tools write it too (Project
Online, Primavera, many planners). Besides the table: milestones come from the Milestone flag (or a zero duration), `Critical` and
`TotalSlack` set the critical flag and the float, predecessor links bring type and lag, the calendars bring working days and
holidays (with base calendars), and the other text and outline code fields become activity codes named by their alias (so `Level`
and `Trade` columns can drive the Configure step as they do in P6); number fields become user fields. Inactive tasks and the project summary
task (UID 0) are left out. To keep stable IDs, add a text field called **Activity ID** in Project and fill it.

**CSV** is what Excel writes with *Save As, CSV*, comma or semicolon separated, UTF-8 or Windows-1252, with quotes where a cell has the
separator. The header row is found among the first ten rows, so a `Project;Name` and a `Data date;2027-05-19 08:00` row can sit above it. Column names
are matched without regard to case, spaces, dashes and underscores:

| Column | Accepted names |
| --- | --- |
| ID | id, activity id, activity code, code, task id, task code |
| Name | name, activity name, task name, task, activity, description |
| Start (required) | start, start date, planned start, early start |
| Finish (required) | finish, finish date, end, end date, planned finish |
| Actual | actual start, actual finish (actual end) |
| Baseline | baseline start, baseline finish (target start, target finish) |
| Progress | % complete, percent complete, progress |
| WBS | wbs, group (levels separated by `/` or `>`), or parent, parent id (another row's ID) |
| Type | type (task, milestone, finish milestone, summary, loe, resource) or milestone (yes/no) |
| Links | predecessors: IDs separated by `;`, `|` or a space, each with an optional `FS`, `SS`, `FF` or `SF` and a lag such as `+2d` or `-4h` (no spaces) |
| Critical | critical, driving (yes/no) |

Every other column with values becomes an activity code named after its header (a column of numbers becomes a user field), so a
`Level` and a `Trade` column work with **Configure** at once. An ID or a name and a start and a finish are required. Dates may be
ISO (`2027-03-14`, with `08:00`), `14.03.2027`, `14/03/2027` or `03/14/2027`, `14 Mar 2027`, `Mar 14, 2027` or Excel serial numbers. Day
before month, or month before day, is decided by looking down the column for a day above 12, then at the other date columns; if the file
cannot tell, it is **refused with a message naming the column and the row**, and you write the dates as `2027-03-14`. A date without a time is
08:00 for a start and 17:00 for a finish (a milestone finishes when it starts); percent may be 0 to 100, `45%` or a fraction. An
unreadable date, or a missing column, stops the read with the row number and the column. Rows with no start or finish are kept but take no part
in the film, with a warning.

**IFC work schedule.** A model saved by this viewer with the 4D box on carries an `IfcWorkSchedule` named *Xray 4D* with one `IfcTask`
per linked activity (the task code is the activity ID, the dates are those of the plan), `IfcTaskTime` with schedule and actual dates, the
task-to-element assignments and the `IfcRelSequence` predecessor links. Press **Use the schedule in the model** in the Link step to read it back: the
codes and dates are the ones that were saved. A work schedule from another 4D tool is read the same way (IFC4 and IFC4X3; IFC2X3 keeps
its times elsewhere and is not read). A file with several work schedules asks for one. Only the activities that had elements are in
the saved schedule; to bring back every activity, keep the schedule file.

**Baseline.** Any of the formats can be the baseline, matched to the schedule by activity ID, in the viewer (**Baseline** in the Schedule
section) and on the command line (`--baseline`). A P6 baseline holds the baseline project; for a Microsoft Project file, the baseline is the file itself
(save the earlier version as its own XML).

## 28.2 What the dataset contains

The LinkML dataset has these parts. The schema is in `schema/linkml/xray_4d.yaml`; chapter 34 shows how to use it.

- `model` and `schedule`: which model (identity key, file name, hash, IFC schema) and which schedule (file hash, project,
  data date).
- `activities`: code, name, WBS path, type, status, start, finish, and the location, trade and zone of each.
- `model_elements`: class, name, storey and the three labels of each element.
- `assignments`: every location, trade and zone record, with source, confidence, reasons and status.
- `links`: activity, role (build or remove), elements, source, confidence, reasons, split, rule and status.
- `ties`, `unlinked_activities` and `unlinked_elements`: what is left for a person.

Schedule dates carry no time zone, as P6 writes them. Timestamps of records (`created_at`, `reviewed_at`) do.

### Privacy

The name of who reviewed a record (`reviewed_by`) is personal data. The viewer never writes it. If another tool puts it
in a dataset, it stays in the dataset. It never goes into share links, packed pages or the IFC unless you opt in.

## 28.3 Reading a configuration

The sample configuration is short enough to read whole. Its parts, in order:

- `schedule`: which project, and where location and trade live in the schedule. The sample says `{ "code": "Level" }` and
  `{ "code": "Trade" }`: the activity code types of those names. Other sources are a user field, a WBS level, a pattern on
  the WBS path and a pattern on the activity name.
- `model`: where the same labels live on the model side. The sample reads the saved property `Xray_4D.Location` first and
  falls back to the storey; for trade it reads `Xray_4D.Trade`.
- `values`: translations from schedule values to model values, such as `EG` to `Erdgeschoss` and `DG` to `Dachgeschoss`. A key
  written between slashes is a pattern: `/^L(\d+)$/` with the target `Level $1` turns `L3` into `Level 3`. With no match,
  the schedule value is used as it is.
- `tradeQueries`: one query per trade in the query language of chapter 8. The sample has twelve, from `CONC-SLAB` to
  `RAILINGS`.
- `activities`: exceptions for one activity: a query, a list of GlobalIds, a `role` of `remove`, or a `split`. The mark
  **Not modelled** (chapter 26) is stored here too, as `notModelled: true`. The sample marks 25 activities this way.
- `split`: how elements of an activity appear over its days (chapter 26). `*` is the default.
- `style`: the film options of chapter 27, including the trade colours, the explode choice (each floor apart), the fade-in time, issues and
  drawings in the film, the finale, `zoneCameras` (a saved-view name for each storey, "Camera per floor") and the switches for the legend and the strip.
- `temporaryWorks`: the rules for scaffold, falsework and formwork (chapter 27A). A file without it works as before. A file with another version number
  gives no temporary works and a problem on import.

Because the configuration holds queries, and queries depend on names in the model, a configuration is tied to a family of
models, not to one file. Keep one per project, next to the schedule export, and edit it when the model changes.

## 28.4 Limits and gotchas

- The configuration is JSON only. A YAML configuration is refused by the command line.
- The tab edits one source per attribute; a file with more keeps them, but only the first is edited in the tab.
- A mapping-only export has no schedule. The links export has one.
- The sidecar of a glb carries no saved 4D values. Always keep the IFC.
- A progress file is read for the schedule file it names (its hash). Records of another schedule still open and are listed as conflicts where the activity is not found.

## See also

- Chapter 26: where the exports are made. Chapter 29: what a share link carries, and that 4D is not in it.
- Chapter 32: the command line reads and writes the same files.
- Chapter 34: the same dataset as SQL tables.
