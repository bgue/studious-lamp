# Phase 2 tour: work packaging, requisitions, scaffolds, quality, permits, forms and the newest work (certified schedules, Models and the viewer pane)

**Status: Phase 2 in progress.** This tour shows what waves 2 to 4 added on top of the Phase 1 platform, with screens, and ends with the newest increments (P2-VP2 and P2-SCH2), which have command-line transcripts and, for the web pieces, words only: "web screen: next pass". Waves 2 to 4 were built for the terminal (TUI and CLI) first. The web client has since added pages for some of the same logs (IWPs, constraints, readiness, requisitions, work orders, external packages, forms and Models); they are not in this tour yet (web screen: next pass), and the punch list, scaffolds, inspections, permits and schedules have no web page. The newest reports are [P2-VP2](P2-VP2.md) and [P2-SCH2](P2-SCH2.md).

Purpose: show, with real screenshots and a plain account of today's practice, how Throughline now carries a construction project from the work breakdown to the work face: interim work packages (IWPs) with constraints and readiness checks, the weekly planning cycle, requisitions and work orders, the punch list, schedules and external packages, scaffolds and the tool crib, inspections, permits to work and forms. Every screenshot is generated: `just tour phase2` (`uv run python dev/tour/phase2.py`) builds the demo project P200 with the project generator, drives the real terminal UI headless as named people, runs the real `tl` commands for the transcripts, and writes the SVG files under `tour/phase-2/`. Read [PHASE-1-TOUR.md](PHASE-1-TOUR.md) first for the identity, documents, schedules and correspondence these build on.

## What these increments added

**P2-W0** gave each module its own roles and access words, and the readiness contract ([P2-W0 report](P2-W0.md), Phase 1 tour section 25). **P2-I1** added field work packaging, part 1: the WBS, construction work areas (CWAs), construction work packages (CWPs) and the path of construction ([P2-I1 report](P2-I1.md)). **P2-I2** added the IWP with its scope items, constraints, readiness checks, the two sign-offs, the issue and the hold. **P2-I3** added materials ([P2-I3 report](P2-I3.md)). **P2-I4A** added requisitions and work orders, and **P2-I4B** the scaffold register, inspections of scaffolds, the green tag and the tool crib ([P2-I4B report](P2-I4B.md)). **P2-I5** added the weekly cycle (look-ahead, release, commitments, progress), the rules of credit and the IWP work pack. **P2-PUNCH** added the punch list, **P2-INSP** inspections and checklists, **P2-PTW** permits to work with isolations and gas tests, and **P2-FORMS** the forms engine. **P2-SEED** built the demo project P200 that every screen below shows. **P2-WEB1** and **P2-VP1** put the first web pages and create forms on the web client ([P2-WEB1](P2-WEB1.md), [P2-VP1](P2-VP1.md)). **P2-VP2** added the viewer pane and its bridge, Models, web photo uploads and the RFI create form, and **P2-SCH2** the certified schedules ([P2-VP2 report](P2-VP2.md), [P2-SCH2 report](P2-SCH2.md)).

The demo project is made up: **P200**, a brownfield expansion of a refinery hydrotreater unit with six areas, eight disciplines and four contractors. Its people are `mokafor` (project administrator), `ipetrov` (document controller), `lhartmann` (project engineer), `treyes` (materials coordinator), `cbrooks` and `pnair` (foremen), `hsato` (quality inspector), `odoyle` (RFI author) and `gwhitfield` (the client's read-only representative). Each screen is opened as one of them, and the title of the screenshot says which. The calendar's "today" is 2026-11-06; command transcripts run on a frozen clock that moves three minutes with each command, so every run gives the same output.

**What is and is not enforced.** Every screen reads through the confidentiality filter of Phase 1: a record the person may not read is absent, not marked hidden. Writes need the access word of the command (`user`, or `controller` for the controlling acts such as sign-off, issue, tag green, verify and review), and the person who did a step may not be the one who verifies it (a punch item, an inspection, a form). Agents propose and a person accepts. These tours show the screens as the named person sees them; they do not prove the rules, the demos and walking tests do (`just demo P2-I5`, `P2-INSP`, `P2-FORMS`, `P2-SCH2`, `P2-VP2`).

| # | Increment | Capability | Screens |
|---|---|---|---|
| 1 | P2-I2 | [The IWP register](#1-the-iwp-register) | `01` |
| 2 | P2-I2 | [Constraints on any record](#2-constraints-on-any-record) | `02` |
| 3 | P2-I2 | [Readiness checks](#3-readiness-checks) | `03` |
| 4 | P2-I5 | [The weekly cycle](#4-the-weekly-cycle-look-ahead-release-commitments-progress) | `04` to `07` |
| 5 | P2-I4A | [Requisitions and work orders](#5-requisitions-and-work-orders) | `08`, `09` |
| 6 | P2-PUNCH | [The punch list](#6-the-punch-list) | `10` |
| 7 | P2-I1, P2-SEED | [Schedules and external packages](#7-schedules-and-external-packages) | `11`, `12` |
| 8 | P2-I4B | [Scaffolds and the tool crib](#8-scaffolds-and-the-tool-crib) | `13` to `15` |
| 9 | P2-INSP | [Inspections](#9-inspections) | `16`, `17` |
| 10 | P2-PTW | [Permits to work](#10-permits-to-work) | `18`, `19` |
| 11 | P2-FORMS | [Forms](#11-forms) | `20` to `22`, `24` |
| 12 | P2-SCH2, P2-VP2 | [The newest work](#12-the-newest-phase-2-work-certified-schedules-models-the-viewer-pane-uploads-and-the-fragment-grammar) | `25` to `28` |

## Regenerating locally

Run `uv sync --all-packages` once first. The tour needs no Postgres and no network: it builds P200 in a temporary SQLite ledger (about a minute and a half) and then takes the shots (about the same).

- `just tour phase2` rewrites `tour/phase-2/` (this tour); `just tour phase2 some/dir` writes to another directory. The output is deterministic: a second run on unchanged code changes no SVG.
- The tour exits 1 if a plain screen shows technical text. As of this version the constraints screen (shot 02) does: its owner column shows the account string (`user:cbrooks`) instead of the person's name. The SVGs are still written; the finding is in section 2.
- Shot `23` (the Intake log) is not made: no intake item exists in P200, so the screen has nothing to show.

## 1. The IWP register

![The IWP register of P200: each interim work package with its state, scope, hours, readiness and blocking constraints](tour/phase-2/01-iwps.svg)

**Reproduce:** `just demo-project` builds P200 (it prints the `TL_SCHEMA_DIR` the clients need); then `TL_PROJECT=P200 just tui`, open the command palette (`Ctrl+P`) and choose `iwps`. At the terminal: `uv run tl awp iwp ls --project P200` and `tl awp iwp show P200-IWP-CIV-0001 --project P200`. Runbook: `docs/runbooks/iwp-readiness.md`.

**Standard activity.** The planner keeps the packages of next week's work in a spreadsheet or a planning tool, with the drawings, the material list and the permits chased by hand. Which packages can start is a meeting question, answered from memory.

**Novel approach.** An IWP is a record with a state (Draft, In development, Constraint check, Ready, Issued, In progress, Field complete, Closed, with On hold, Split and Cancelled on the side), a scope of items, a foreman and a planned window. The register shows each package with its discipline, scope count, planned hours, how many of its ten readiness checks pass (`9/10`) and how many blocking constraints are open, and the panel under it shows the scope of the highlighted package. The columns are the same facts the commands and the API read (P2-I2).

**Unique value.** One list answers "what can start?": a package is Ready when its checks pass, not when someone says so. Honest limits: the register reads; creating, scoping, issuing and holding are commands (`tl awp iwp ...`) and the weekly screens of section 4. The web has an IWP page (`/web/p/P200/iwps`), web screen: next pass.

## 2. Constraints on any record

![The constraints of P200: what holds work back, who owns it, when it is needed and how old it is](tour/phase-2/02-constraints.svg)

**Reproduce:** `uv run tl constraint ls --project P200`, `tl constraint show P200-CON-0001`, in the TUI palette `constraints`. Shown here as `gwhitfield`, the client's read-only representative, who reads every module. ADR-0024.

**Standard activity.** A constraint is a line in a log kept by the planner ("scaffold not erected", "waiting for the permit"). It names a work package at best, and nobody can tell from the line whether the work could have started anyway.

**Novel approach.** A constraint is a core record that can sit on any record, not only an IWP: a requisition, a work order or a WBS node can be held too. It names the move it holds back (`phase`), whether it blocks or only advises (`severity`), what must happen to clear it (a record, or a plain reference such as a purchase order that is not tracked yet), an owner and a need-by date. A constraint is raised by a person (source `Manual`) or by a rule or a readiness check, and the screen shows the age with a mark when it passes its need-by date.

**Unique value.** A hold is a record with an owner and a date, so the list can be sorted by who has to act. Honest limits: the owner column prints the account string (`user:cbrooks`) and not the person's name, which the tour's own leak check reports; this is a display defect of the log, not fixed here.

## 3. Readiness checks

![The ten readiness checks of one IWP: constraints cleared, documents, inspections, labour, materials, permits, scaffold and more, each with its state and what to do about it](tour/phase-2/03-readiness.svg)

**Reproduce:** `uv run tl awp readiness show P200-IWP-CIV-0001 --project P200`, `tl awp readiness ls --project P200`; in the TUI the readiness screen opens from the IWP register. Runbook: `docs/runbooks/iwp-readiness.md`.

**Standard activity.** Readiness is a checklist on a form, ticked by the foreman at the last moment, after the crane has been booked.

**Novel approach.** Ten checks are computed from the records the project already holds and shown as `ok`, `blocked` or `n/a`, each with a "resolve via" pointer to the record that fixes it (here two open constraints). A check that does not apply says why in words: "no permit is planned for this work package", "an approved labour requisition covers the planned window". The first check, "constraints cleared", counts the open blocking constraints of section 2, so the two screens agree. The result is `9/10 passing (2 ok, 7 n/a, 1 blocked)`.

**Unique value.** A package's readiness is a result of the project's own records and can be explained line by line. Honest limits: two checks are not computed yet and say so on the screen (the model slice, "model records are built in Phase 3", and the hand-over of predecessor work); seven of ten show `n/a` for this package because it has no documents, inspections or permits attached in the demo.

## 4. The weekly cycle: look-ahead, release, commitments, progress

![Step 1, the look-ahead: the activities of the next four weeks, from the schedule](tour/phase-2/04-lookahead.svg)

![Step 3, the release: the Ready IWPs waiting for their two sign-offs](tour/phase-2/05-release.svg)

![Step 4, the commitments of the open week (still empty: nothing committed yet)](tour/phase-2/06-commitments.svg)

![Step 5, the progress of the IWPs in field work](tour/phase-2/07-progress.svg)

**Reproduce:** `uv run tl awp look-ahead --project P200 --weeks 4`, `tl awp week open|commit|outcome|close|ls|ppc`, `tl awp iwp sign-off|issue|start-work|complete-field`; in the TUI palette choose `week` and press `1` to `5` for the steps. Runbook: `docs/runbooks/weekly-cycle.md`. Demo: `just demo P2-I5`.

**Standard activity.** The weekly planning meeting works from a printed look-ahead and a whiteboard. Commitments are written on paper, whether they were met is remembered on Friday, and the "percent plan complete" is calculated by hand if at all.

**Novel approach.** One screen walks the cycle in five steps. The look-ahead reads the schedule (section 7) four weeks ahead and shows the IWPs linked to each activity (none yet in the demo). The release step lists the Ready IWPs: two different people who hold a sign-off role sign each (`signoffs 0 of 2`), and a controller issues the package to its foreman. The commitments step opens an ISO week, commits issued IWPs to it with hours and a foreman, records each outcome as done or missed with a reason from a list, and closing the week writes the plan percent complete (PPC). The progress step starts field work and completes it, and the earned percentage follows the project's rules of credit (`tl awp roc`).

**Unique value.** The promise (commitment), the reason for a miss and the PPC are records, so the weekly meeting reads from the ledger and a missed week names its reason. Honest limits: the commitments screen shows the open week as an empty draft, because the demo has not committed anything to it; a closed week is final, there is no reopen; the web has no weekly page.

## 5. Requisitions and work orders

![The requisitions of P200: labour, material, general and scaffold, each with its state, priority and need-by date](tour/phase-2/08-requisitions.svg)

![The work order backlog: the work orders that approval opens](tour/phase-2/09-work-orders.svg)

**Reproduce:** `uv run tl req raise-labor|raise-material|raise-general|raise-scaffold`, `tl req approve|reject|cancel`, `tl req ls --project P200`, `tl wo schedule|assign|start|complete|close|ls`; in the TUI palette `requisitions` and `work-orders`. Runbook: `docs/runbooks/requisitions.md`. Demo: `just demo P2-I4`.

**Standard activity.** A foreman asks for a crane, a crew or a delivery by phone or on a form, and the request is chased until it happens. A "work order" is whatever the planner or the stores clerk writes down afterwards.

**Novel approach.** A requisition has a kind (labour, material, general, scaffold), a requester, a priority, a need-by date and the IWP or CWP it serves, and it inherits that record's confidentiality. Approval by a superuser opens a work order in the same step; the work order moves Open, Scheduled, In progress, Done and Closed, and closing it closes the requisition. A blocking constraint on a work order refuses its start. An agent may propose a requisition; it never approves.

**Unique value.** The request, its approval and the work it opens are one chain of records, and the readiness check "labour requested" (section 3) reads it. Honest limits: stock fulfilment, first-in first-out lots, the shortage constraint, the labour forecast, `tl req report` and write actions in the TUI are not built (deferred); the backlog screen shows labour work orders that are all still Open and unassigned in this demo. Both logs have a web page, and the web has create forms for the labour, material and general requisitions (P2-WEB1, P2-VP1); web screen: next pass.

## 6. The punch list

![The punch list of P200: items by state, category, area, system, due date and assignee](tour/phase-2/10-punch.svg)

**Reproduce:** `uv run tl punch raise|clear|verify|reopen|void`, `tl punch ls --project P200 --state Open --overdue`; in the TUI palette `punch` (keys `s`, `c`, `o`, `m` filter; on an item `c` clear, `v` verify, `o` reopen). Runbook: `docs/runbooks/punch-list.md`. Demo: `just demo P2-PUNCH`.

**Standard activity.** Punch lists are spreadsheets or marked-up drawings walked at the end of the job; items are cleared in one copy and "verified" in another.

**Novel approach.** A punch item is a record raised from any record (an inspection or a work package, for example), with a category A, B or C, an area, a system, a due date and an assignee. It moves Open, Cleared, Verified or Void; clearing needs a note, and the person who cleared an item may not verify it, even holding the controller word. A failed question in an inspection (section 9) raises its punch item by itself.

**Unique value.** The list is the one the inspector, the foreman and the client read, and who cleared and who verified are on the record. Honest limits: raising, editing and voiding are not in the TUI (the terminal or the API do them). The punch item is the first type of the Issue engine planned for Phase 3.

## 7. Schedules and external packages

![The schedules of P200: MAIN with its four weekly snapshots, one Published and current](tour/phase-2/11-schedule.svg)

![The packages of P200: engineering and procurement packages with their status, forecast and the CWPs they feed](tour/phase-2/12-packages.svg)

**Reproduce:** `uv run tl xer show --project P200 --schedule MAIN`, `tl xer publish|compare|look-ahead`; `uv run tl awp package ls --project P200`; in the TUI `F12` (schedules) and the palette `packages`. Runbook: `docs/runbooks/schedule-snapshots.md`.

**Standard activity.** The schedule is a P6 file emailed each week; which version is "the schedule" is a question of who sent it last. The dates of the engineering and procurement packages live in other people's trackers.

**Novel approach.** Each weekly P6 export is an immutable snapshot (Valid, Published, Superseded) with its data date, activity count and warnings; the screen lists them newest first and marks the current one, and the panel names the snapshot it compares with (`tl xer compare` shows the differences). External packages (EWP for engineering, PWP for procurement) are mirrored in the project as references with a status and a forecast date, linked to the CWPs that wait on them, and can be flagged as a constraint source.

**Unique value.** "The schedule" is one named snapshot and the dates other people forecast sit beside the work that depends on them. Section 12 adds the next step: certifying a snapshot as the schedule of record. Honest limits: only P6 XER is read; the package screen mirrors dates entered by a person, it does not integrate with the engineering or procurement system.

## 8. Scaffolds and the tool crib

![The scaffold register: scaffolds in their states with tag, last inspection and next due](tour/phase-2/13-scaffolds.svg)

![One scaffold with where it stands, what it is for, which request and work package it serves, and its inspections](tour/phase-2/14-scaffold-record.svg)

![The tool crib TC1: one line to issue or return a tool, by tool and person](tour/phase-2/15-toolcrib.svg)

**Reproduce:** `uv run python -m dev.seed.demo_project` builds P200; in the TUI palette `scaffolds` (keys `s` state, `o` overdue, `x` export) and `toolcrib`. Scaffold writes are API commands (`RegisterScaffold`, `DesignScaffold`, `ErectScaffold`, `InspectScaffold`, `TagScaffoldGreen`, `ReleaseScaffold` and the rest); there is no `tl scaffold` command. Runbook: `docs/runbooks/scaffold.md`. Demo: `just demo P2-I4` (clauses 5 to 7).

**Standard activity.** A scaffold's status is a coloured tag on the scaffold and a clipboard in the scaffolder's cabin. The tool crib is a paper register or a spreadsheet, so which tool is with whom is known by asking.

**Novel approach.** A scaffold request becomes a scaffold record that moves Requested, Designed, Erecting, Inspected, In Use, Modify, Dismantle and Removed. A pass inspection tags it green (a controller act), a failed one leaves it Erecting or sends it to Modify, and a job each day flags the standing scaffolds past their inspection interval (seven days by default). The readiness checks `scaffold_tagged` and `labour_requested` read this. The tool crib is one line, `tool, person, xN`, on keys `F2` issue and `F3` return, and it works in lots as well as single items.

**Unique value.** "Is it tagged?" is a field on a record that the work package's readiness reads, not a tag someone has to go and look at. Honest limits: the demo has one scaffold (Designed, so no tag and no inspections yet, as the screens show); the tool crib shot is the line before any issue or return; there is no scaffold CLI, and scaffold hire quantities are not built.

## 9. Inspections

![The inspection log: planned, scheduled, done, verified and cancelled inspections, with hold, witness, review or surveillance point and the result](tour/phase-2/16-inspections.svg)

![One Done inspection that was rejected: the failed questions are shown in words with what happens next](tour/phase-2/17-inspection.svg)

**Reproduce:** `uv run tl checklist create|publish`, `tl insp plan|schedule|record|verify|reinspect|cancel`, `tl insp ls --project P200`, `tl insp show P200-INS-0009 --project P200`; in the TUI palette `inspections`. Runbook: `docs/runbooks/inspections.md`. Demo: `just demo P2-INSP`.

**Standard activity.** The inspection and test plan is a table in a PDF, the inspector's results are on paper forms, and a rejected item is chased by phone. Whether an IWP's hold point has a scheduled inspector is found out at the work face.

**Novel approach.** An inspection is planned against a record (an IWP, a tag, a document) at a point type (hold, witness, review, surveillance), scheduled with a published checklist and an inspector, and recorded by answering the checklist. The result is computed, not typed: reject when a required question fails, conditional when only an optional one fails, accept otherwise. Each failed question raises a punch item (section 6). The person who recorded it may not verify it; a rejected or conditional one is reinspected as a new inspection that names the first. The readiness check `inspections_planned` reads the schedule.

**Unique value.** The result follows from the answers, and every failure has its follow-up record. Honest limits: the inspection create form on the web with photos was dropped from P2-VP2 and comes back as its own ticket; the Phase 3 quality work (NCR, CAR, ITPs, calibration) is not started.

## 10. Permits to work

![The permit register of P200: twenty permits in every state, by type, area, holder and validity](tour/phase-2/18-permits.svg)

![One Active hot work permit: where, who, the approvals, the precautions ticked and the gas tests with their results](tour/phase-2/19-permit.svg)

**Reproduce:** `uv run tl permit request|approve|issue|revalidate|suspend|resume|handback|close|cancel`, `tl permit ls --project P200`, `tl gastest record <permit> <pass|fail>`, `tl isolation apply|verify|remove`; in the TUI palette `permits`. Module: `packages/tl-modules/permits/README.md`.

**Standard activity.** A permit is a carbon-copy book or a PDF; its gas tests are written on the back, and whether a permit is still valid at three in the afternoon is the permit officer's memory.

**Novel approach.** A permit has a type (hot work, confined space, work at height, excavation, isolation, general) and a table of what each type demands: whether a gas test and an isolation are needed before issue, the longest validity (one shift for hot work and confined space, seven days for the rest) and the precautions to tick. It moves Requested, Approved, Active, Suspended, Handed back, Closed, with Rejected and Cancelled, and `Lapsed` is not a state but what the register shows once the valid-until time has passed. The permit record lists its gas tests newest first (here Pass, Pass, Fail) and the three people of the chain: who asked, who approved, who issued.

**Unique value.** What is Active right now and until when is a query, and the permit is linked to the IWP it serves, so the readiness check "permits planned" has something to read. Honest limits: there is no web page for permits.

## 11. Forms

![The form submissions log: each form with its number, template, state, author and date](tour/phase-2/20-forms-log.svg)

![One accepted pre-use check: each question in words with its answer, and the review](tour/phase-2/21-form-submission.svg)

![The runner of the toolbox talk, mid-fill: question 3 of 7, two answers given](tour/phase-2/22-form-runner.svg)

![tl report form-submissions: one CSV row per submission the signed-in person may read](tour/phase-2/24-report-form-submissions.svg)

**Reproduce:** `uv run tl form publish|fill|submit|review|ls|show`, `tl form ls --submissions --project P200`, `tl report form-submissions --project P200`; in the TUI palette `forms` (key `2` for the templates, `f` to fill one). Runbook: `docs/runbooks/forms.md`. Demo: `just demo P2-FORMS`.

**Standard activity.** Toolbox talks, pre-use checks and job hazard assessments are paper forms in a binder; the supervisor collects them on Friday and a typist enters the few that matter.

**Novel approach.** A form is a published template of questions (the toolbox talk has seven), a submission is a record with its own number and state (Draft, Submitted, Returned, Accepted, Voided), and the answers are stored against the questions. The runner asks one question at a time, skips an optional one on an empty line, goes back one with Up, and shows a review page before sending; a draft can be saved and resumed, and nothing is written when the person leaves. A controller who did not fill the form accepts or returns it with a note. A form can also be bound to a record: an inspection or a permit offers a form whose answers go through that record's own command. A form carrying a restricted answer class (the job hazard assessment) is only for those who may read it; a privileged one is visible to its author only.

**Unique value.** The foreman answers one question at a time, the reviewer sees each answer in words, and the report is a query. Honest limits: the public intake link (`/i/<code>`) is not built and intake is signed-in only, so shot 23 (the Intake log) is not made; the web form pages take a body of at most 64 KiB; forms on the web are not in this tour yet (web screen: next pass).

## 12. The newest Phase 2 work: certified schedules, Models, the viewer pane, uploads and the fragment grammar

This chapter covers what landed last: P2-SCH2 (done 2026-12-10) and P2-VP2 (done 2026-12-10). Four screens are transcripts of real commands on P200 (`25` to `28`, made by `dev/tour/phase2.py`); the rest are web pieces whose screens are not made yet.

### 12.1 Certified schedules

![Certifying snapshots of MAIN: a user is refused, the document controller certifies a baseline and two updates, the newer update takes over, two refusals, then the list](tour/phase-2/25-certified-certify.svg)

![Reading the schedule of record: a day before the first certification, the header of a past certification, the activities and relationships a page at a time](tour/phase-2/26-certified-read.svg)

**Reproduce:** `uv run tl certified certify 4 --project P200 --schedule MAIN --kind update --note "Week 4 update"` as a holder of `schedule.certify` (the document controller or an admin), then `tl certified ls|show|activities|relationships`. Export every row: `tl certified activities MAIN 3 --project P200 --format csv --all --out main-c3-activities.csv`. Reference `docs/reference/certified-schedules.md`; runbook `docs/runbooks/certified-schedules.md`; demo `just demo P2-SCH2` (eight clauses, both adapters).

**Standard activity.** The schedule of record is a P6 file that someone saved as "baseline" or "approved" in a shared folder. Downstream reports take whatever is there, and which update was in force on a given day is reconstructed from emails.

**Novel approach.** Certifying is one act by one access word: a document controller picks a published snapshot of a schedule and a kind from the project's list (`baseline`, `update`, `recovery` by default; the setting is `schedule.certification_kinds`), with an optional note. The result is a certification, `MAIN#C3`. Per schedule and kind the highest number is current, an earlier one stays readable as past with the number that replaced it, and a certification is never edited, withdrawn or deleted: a correction is a new certification. The snapshot must be Published or Superseded, and the number given is the snapshot's, not the certification's. The read side is flat and paged: the header, the activities and the relationships as JSON or CSV, 1 to 5000 rows a page, `--all` to walk every page, and "as of a day" gives what was in force on that UTC day (before the first certification the answer is `none`, not an error). The same rows are served by routes under `/projects/{project}/certified-schedules`, with `X-Next-Offset` headers on CSV pages, and a CSV text cell that starts with `=`, `+`, `-` or `@` gets an apostrophe. A missing, other-project or unknown certification answers with the same 404 bytes.

**Unique value.** A downstream report reads one stable table, "the schedule of record as of that day", without touching P6, and the rows of a certification never change. Honest limits: only the flat fields are carried (17 activity columns and 4 relationship columns; no late dates, free float, constraints or cost); the screens show the commands, not a web page; today agent tokens are refused on the read routes and the four MCP read tools are registered but closed to agents, and the owner answered on 2026-12-11 that agents may read them (the piece AGENT-READ opens it, not built yet); selective grants of `schedule.certify` to named experts, agents included, are a later design. Open owner questions S1 to S3 keep their defaults (one act, a kind per certification, no reporting periods).

### 12.2 Models

![Models on the command line: an external model, a stored one, a refused address, a new revision, a scope, the list, one model, and a refused retire](tour/phase-2/27-models-cli.svg)

**Reproduce:** `uv run tl model register "Level 3 deck" --project P200 --locator https://files.example.com/deck.ifc` (or `--document <document key>` for a stored model), `tl model add-revision`, `tl model scope add`, `tl model list|show`, `tl model retire` (controller). On the web: `/web/p/P200/models`. Runbook: `docs/runbooks/models.md`; module `packages/tl-modules/models/README.md`.

**Standard activity.** Models are files on a shared drive or in the design team's cloud; which version a drawing or a work package refers to is known by the file name.

**Novel approach.** A Models record is either stored (it names a document of the project, so document control, revisions and confidentiality apply) or external (the platform keeps only an https address of at most 2000 characters, with no user part, and never fetches, proxies or previews it). A new address of an external model is a new numbered revision; a scope is a named part of a model that can be tied to an IWP or a CWA. An external model always carries the notice "external, access not enforced by the platform", and no command takes a class for it, so it is `internal`. A model hidden from a reader is not in the list or its count.

**Unique value.** The project has a register of which models exist, which address is current and which parts of them matter to which work, without the platform pretending to control files it does not hold. Honest limits: opening a model from a record, the byte route that serves a stored model, a command that sets a class on a Models record, a single-model web page and demo models are MOD-2 and MOD-3, approved by the owner on 2026-12-11 and not built; retiring needs the controller word, as the last line of the screen shows.

### 12.3 The viewer pane and the bridge

Web screen: next pass. The web shell has a collapsed 40 px rail on the right edge that opens a pane with a model and image viewer hosted by the company on another site. Nothing loads until a person presses the rail ("Show the model"). The pane is off until three things are set in order: an admin sets the viewer's address (`tl config set viewer.origin https://viewer.example.net --company --reason "..." --accept-risk`, its registrable domain must differ from the product's and `api.public_base_url` must be set first), the company allows it (`viewer.pane.allowed`), and a project switches it on (`viewer.pane.enabled`); the server is restarted because the origin is read once at start-up. Each person has two switches on "My preferences" (`/web/me/preferences`): the pane (`ui.web.viewer_pane`, on by default) and navigation between the viewer and the page (`ui.web.viewer_navigation`, off by default), and the rail menu has "Turn off for me". A company lock fixes either switch for everyone.

The page and the viewer talk through a bridge of twelve message types, six each way (`hello`, `open`, `show`, `clear`, `close`, `result` from the page; `ready`, `selection-changed`, `create-from-selection`, `attach-view`, `navigate`, `need-packet` from the viewer), in a closed envelope `{tl: 1, type, id, json, blob?}`. Only the server builds the open packet, after it has checked that the signed-in reader may see the model; it carries the fragment (section 12.5), a label, one to twenty sources marked `signed` (our stored file, a token valid a few minutes) or `external`, and a time to live. No cookie, session or CSRF token, account name, record id or record text crosses the bridge, and the page accepts a message only from the exact configured origin and the frame's own window. Navigation by model is built and off by default. The proof is the fake host page `dev/viewer-kit/fake-host.html` and `just test-js`; a run against the owner's real viewer is the owner's own sign-off. The kit for the viewer's builder is in `docs/reference/viewer-contract/` (grammar page, vector file, message schema, samples, embedding constraints). Runbook: `docs/runbooks/web-client.md` ("The model pane"); decision ADR-0033.

### 12.4 Web photo uploads and the RFI create form

Web screen: next pass. A photo is sent to one checked route, `POST /web/uploads/p/{project}`, with the session cookie and the page's CSRF token in the `X-CSRF-Token` header. Only JPEG, PNG and WebP are taken, recognised by their first bytes and not their name; a body over 16 MiB or a file over 15 MiB is refused, uploads are rate limited, and the same bytes sent twice give the same upload id with `repeated` true. An upload nobody has claimed is held and leaves after 24 hours when `tl file sweep-held` runs (an hourly cron or timer: the server has no scheduler for it). The create forms that take photos are the punch item form (`/web/p/{project}/new/RaisePunchItem`, field "Photos", at most ten) and the new "Raise an RFI" form (subject, question, proposed solution, discipline, date needed, cost and schedule impact, photos), which needed the read word `correspondence.view`.

A create that carries a photo and arrives late is accepted up to 168 hours after the time the person pressed Submit (the setting `forms.late_accept_hours_with_photo`, 72 to 335); past that it is refused whole as `too_late` ("This was raised too long ago to be accepted. Raise it again."), and with a photo that is gone as `upload_missing`; a repeat with the same key writes once. A create without a photo keeps the 72 hour rule. Only this server half exists: the phone outbox that queues a create offline is Phase 3 (SF-CREATE). Runbook: `docs/runbooks/web-uploads.md`; demo `just demo P2-VP2` (eight clauses, both adapters).

### 12.5 The locator and the fragment grammar

![The fragment parser on vectors from the kit: two accepted ones with their canonical form, three refused ones with the reason class kept inside and the one text outside](tour/phase-2/28-fragment-grammar.svg)

**Reproduce:** read `docs/reference/viewer-contract/fragment.md`; the parser is `tl_core.locators.fragment` (`parse_fragment`, `print_fragment`), and its tests read the 155 vectors in `fragment-vectors.json` (32 accepted, 123 refused, all 22 reason classes). The screenshot is a library call, not a `tl` command, because none exists.

A locator is the address of an external model (section 12.2); a fragment is a place inside a model or on a drawing. The grammar `tlf:1` names the document, the revision (or `~`, the current one the reader may see) and, for a model, an optional scope, one to 200 element ids, a section box and a camera; for a drawing a page and a region as fractions of the page. The printed form is canonical and is the only form stored or compared: numbers have no exponent, no `+`, no leading zeros and no `-0`, and parameters come in a fixed order. A syntax check uses the string alone and refuses, among others, any `%` (there is no percent-encoding), keys out of order, a model key on a drawing and a field of view of 0. Every refusal, of every class, shows the person the one text "That location is not available." and never the class. Element ids are format-checked and handed back, never looked up in a model. What turns a fragment into records (the `xref`, the resolver and the `viewer/open` data) and creating a record from a fragment are MOD-2, not built.

**Standard activity.** A "link to the model" is a screenshot with an arrow, or a file name and a sentence ("level 2, east, the third column").

**Novel approach.** A short, strict text names the place, so the same place has the same spelling everywhere and a hostile string is refused before any data is read.

**Unique value.** The contract is frozen and tested from one vector file, so the owner's viewer and the platform cannot drift apart. Honest limits: version 1 of the grammar and the bridge messages is frozen (a change is `tlf:2` or `tl: 2` and an owner decision); nothing resolves fragments to records yet.

## What Phase 2 has not done yet

- **The web shows only some of these logs.** Waves 2 to 4 were built for the terminal first. IWPs, constraints, readiness, requisitions, work orders, external packages, forms and Models have web pages; the punch list, scaffolds, inspections, permits, schedules and the weekly cycle have none (a punch create form exists). The web screens for all of them, and for section 12, are the next pass of this tour.
- **No Phase 3 work.** Quality issues (NCR, CAR), ITPs, calibration, technical data (piping and the rest), completions, stock fulfilment, the field loop with SMS and the phone outbox are Phase 3 (see [PHASE-3-TOUR.md](PHASE-3-TOUR.md)).
- **The model thread is not finished.** Opening a model from a record, creating a record from a fragment and the byte route for stored models are MOD-2 and MOD-3.
- **The constraints screen shows account strings in its owner column** (section 2), and shot 23 is not made (section 11).
- **The tour ran on SQLite.** The demos named in each section run on SQLite and Postgres.

The reports behind the sections are [P2-W0](P2-W0.md), [P2-I1](P2-I1.md), [P2-I3](P2-I3.md), [P2-I4B](P2-I4B.md), [P2-WEB1](P2-WEB1.md), [P2-VP1](P2-VP1.md), [P2-VP2](P2-VP2.md) and [P2-SCH2](P2-SCH2.md); the Phase 1 platform they build on is shown in [PHASE-1-TOUR.md](PHASE-1-TOUR.md).
