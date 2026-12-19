# Phase 3 tour: work in progress

**Status: nothing of Phase 3 is built yet.** This tab starts with the plan, in the order the owner set on 2026-12-10, and fills as pieces merge: each piece that lands adds its screens and its words under its own section, and its row in the status table moves from `planned` to `on trunk`. Until then there are no screenshots here, and nothing on this page describes a screen that does not exist. The finished work this phase builds on is in [PHASE-2-TOUR.md](PHASE-2-TOUR.md).

Sources: `docs/build-spec/roadmap-2026-12-10.md` (the owner's order and answers of 2026-12-11), `docs/build-spec/09-phase3-plan.md` and `phase3-implementation-sketch.md` (module detail, written on 2026-10-20 before the reorder). Where the roadmap and the older plan differ, the roadmap wins.

## What Phase 3 delivers, in the owner's order

These are rows 3 to 8 of the roadmap, numbered 1 to 6 here.

1. **Stock fulfilment (REQ-1).** A material requisition can be raised and approved today, but it is not yet filled from stock. REQ-1 adds first-in first-out stock lots, a shortage constraint that appears when the stock cannot cover an approved line, a `tl req fulfil` command, and a constraint raised automatically from a requisition. It needs the materials and requisitions modules, which are merged.
2. **The field loop: forms, workflows, QR and text messages.** A printed QR code opens a form, the form creates a record, a text message tells or asks a person, and the result shows up in another log. Three things are new and need a design first: workflows (a state machine per record type that an administrator can set up by package, with the steps a form or a text may take); text messages (notices out and replies in, a register of numbers with consent and opt-out, a provider connector that is a connector and not core, rate limits and a cost cap, and no secret or record content in a text beyond a short id and a link; a reply becomes a command through the same access checks as a web form); and consume-and-reflect (a form or text result appears as a record or an update in the log the owner names for that workflow, with the form as the evidence). The order is an ADR, a connector with a fake provider for tests, a slice of the workflow engine, then the first loop end to end.
3. **Quality.** An issue engine with non-conformance reports (NCR), corrective action requests (CAR) and quality surveillance reports (QSR), then inspection and test plans, checklists, inspections, deficiencies and calibration. The punch list already exists and becomes one type of issue.
4. **The technical register** (named the technical data app until 2026-12-19). One module for uniquely identified technical items, with a pack per discipline: piping first (lines, isometrics, spools, welds, non-destructive examination, joints), then electrical (cables, terminations, loops) and structural steel (members, connections, bolting). The engine owns identity, numbering, import, revisions, progress credit and reports once, so a new discipline is a pack and not a module. It replaces the piping and test-package increments of the 2026-10-20 plan as written, and needs a design and an ADR before any build.
5. **The web increment.** Web pages for the logs that have only terminal screens today, built on the forms and workflow base of item 2.
6. **Completions.** Systems and subsystems, inspection and test record templates and their generation, certificates and dossiers (Phase 4 of the plan). It needs items 3 and 4.

Beside these rows: the model thread (MOD-2, the viewer panel and MOD-3) has the owner's go-ahead of 2026-12-11 and may run next to item 1 if the viewer is ready; selective grants of fine access words, such as certifying a schedule, to named experts (agents included) come after item 2 or when the owner names the first expert. The rest of the 2026-10-20 plan (offline replicas, external parties, fast-entry screens, the remaining correspondence domains) has no place in the owner's order yet.

## Status

The tour script for this phase, `dev/tour/phase3.py` (run as `just tour phase3`), is planned and **not yet written**. It will follow `dev/tour/phase2.py`: the demo project P200, the real screens driven headless, a frozen clock, and command transcripts for what has no screen. "Screens" below names where each item's screens will appear on this page.

| # | Item | State | Next step | Screens (planned) |
|---|---|---|---|---|
| 1 | Stock fulfilment (REQ-1) | planned | piece spec | a section on the requisition log with the shortage constraint and `tl req fulfil` |
| 2 | Field loop (forms, workflows, QR, text) | planned | the ADR and the owner's decisions below | a section with the QR scan, the form, the text and the other log |
| 3 | Quality (issue engine, then ITPs and calibration) | planned | after item 2 | a section on NCR, CAR and QSR registers |
| 4 | Technical register | planned | design and ADR (design proposed 2026-12-19: `docs/build-spec/module-designs/technical-register.md`) | a section per pack, piping first |
| 5 | Web increment | planned | after item 2 | web screens, as the Phase 2 tab does |
| 6 | Completions | planned | after items 3 and 4 | a section on systems and certificates |

States: `planned` (named, not started), `design` (an ADR or a design is being written), `building` (pieces in flight), `on trunk` (merged; its screens are on this page).

## What already exists and Phase 3 builds on

- **The forms engine** (ADR-0031): published templates, the runner, drafts, review, forms bound to an inspection or a permit, and a report. [Phase 2 tour, forms](PHASE-2-TOUR.md#11-forms). The store-and-forward outbox is only half built: the server accepts a create delivered late (with a photo, up to 168 hours) and writes it once on a repeated key; nothing on a phone queues a create yet. That is the phone outbox of item 2.
- **QR labels and the workface page** (ADR-0030): a printed code opens a page on the site's own address, codes are stored as hashes, every miss is the same page. The module `qr` and the runbook `docs/runbooks/qr-labels.md` exist; the Phase 2 tab does not tour them yet.
- **Scaffold status** (the register, the green tag and the inspections-due flag): [Phase 2 tour, scaffolds](PHASE-2-TOUR.md#8-scaffolds-and-the-tool-crib). It is a candidate for the first loop (see the owner's decisions).
- **The punch list**: raise, clear, verify, with the failed inspection question that raises one by itself. [Phase 2 tour, punch list](PHASE-2-TOUR.md#6-the-punch-list), [inspections](PHASE-2-TOUR.md#9-inspections). It becomes one type of the issue engine.
- **Web create forms with photos** and the late-delivery window: [Phase 2 tour, uploads](PHASE-2-TOUR.md#124-web-photo-uploads-and-the-rfi-create-form).
- **Certified schedules and their reading API**: [Phase 2 tour, certified schedules](PHASE-2-TOUR.md#121-certified-schedules). Downstream reporting reads one stable table of the schedule of record.
- **Readiness and constraints**: two readiness checks are shown as `n/a` today because they wait for Phase 3 (the model slice and the hand-over of predecessor work). [Phase 2 tour, readiness](PHASE-2-TOUR.md#3-readiness-checks).
- **Public intake forms** (ADR-0032) are designed; the public link is not built and intake is signed-in only until the owner approves it.

## The owner's open decisions

| # | Decision | Default in the roadmap | What waits on it |
|---|---|---|---|
| F1 | The text message provider, and whether inbound replies are wanted at once or notices first | Notices first, replies in the second slice | The field loop connector and its ADR |
| F2 | The first field loop | A scaffold tag or a punch item by QR, with a text to the responsible person | The first end-to-end slice, and the first screens of this page |
| (row 6) | The design of the technical register: how it relates to the engineering module's tag classes and tags and to the work-package scope items, and what a pack is | None: open until the design | The technical register, and completions after it |

The older list of fourteen Phase 3 questions (`docs/build-spec/phase3-owner-questions.md`: replicas, external parties, certificate signers, calibration blocks and others) was written on 2026-10-20 and is still open; the roadmap's order does not need them until the rows that use them start. Owner answers already given: agents are expected to act (2026-12-11); no legacy or migration code before the first deployment (ADR-0034).
