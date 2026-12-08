# P2-VP1 STATE  r=2 base=cf56be7c C=1 ck=0 gate=n/a wt=/home/user/wt/p2-vp1
## BOARD
S1 p mrg f cf56be7c create UI; 811/811 web+tui, api 65, demo cl1-3, mut 5/5
T02 t mrg l a5a59aa9 tl-api declares tl-mod-requisitions
T01a t stg f - labour row promoted, demo clause 4, owns shared test files
T01b t stg f - material, one line; item is a plain text id
T01c t stg f - general; type is a choice of three codes
PHOTO-1a p blk f - held: owner APPROVALS line, ADR-0033 decision 7
## DEC
D1 2026-12-08 owner accepted ADR-0033 decision 8 (CREATE_UI forms from command models); rest of ADR proposed
D2 2026-12-08 owner Q7: keep EXIF GPS as uploaded; Q1 Models (lite); Q4 requisitions, punch, RFI, inspection
D3 2026-12-08 S1 ships CREATE_UI empty; labour_row() was a test-only worked example; T01a promotes it (ticket T01a)
D4 2026-12-08 one command, several forms: CREATE_UI key is (command, variant); RaiseRequisition has labor, material, general; variant is a form field
D5 2026-12-08 requisition and work order logs offer no row actions (no ACTION_UI rows) until REQ-3
D6 2026-12-08 orch "D4", answers Q3: material form = exactly one line (item, qty, unit); item is a plain text field holding the item id (not key); no record kind in W1; EditRequisition adds lines. In T01b
D7 2026-12-08 r2 general form: general_type is a choice of crane_lift, hot_work_support, other (code list is extensible; project codes not offered until a code-list read exists). In T01c
D8 2026-12-08 orch Q-view: form page stays 200 for a viewer; submit shows the API 403 and writes nothing; accepted, no change
D9 2026-12-08 r2 shared seam (supervisor commit): PRIORITY_FIELD, NEED_BY_FIELD, FOR_FIELD and per-ticket markers in create_ui.py and test_create_ui.py, so T01a/b/c merge clean; conftest labour fixture isolates the table; demo clause 3 uses variant=nosuch
## SEC
F1 LO closed S1 review: report silent on "nav one line each"; no nav list exists, logs register via PAGE_MODULES; noted in README, T01a report repeats it
F2 LO accepted S1 review: _options uses type:key as value when two types share a key
## OPEN
Q1 ADR-0033 revision for external model files needs owner read before acceptance raised orch
Q2 hidden-project rule (404 before the command's own word): stands as implemented, S1 merged; ADR-0033 d8 wording to follow in the ADR revision needs orch raised r1
Q4 tl-tui (requisition_text.py, embedded.py, widgets) and tl-web (pages/requisitions.py, work_orders.py) import tl_mod_requisitions without declaring it (T02 fixed tl-api only); create_ui.py adds one more import. A lite ticket (pyproject + uv.lock, same shape as T02) needs orch raised r2
Q5 item field of the material form takes an item id; a person cannot look one up in the web yet. A later wave adds a record pick (list of materials.ProjectItem) needs orch raised r2
## NEXT
1. orch: dispatch T01a, T01b, T01c as ONE workflow (3 tickets = one heavy slot), worktrees /home/user/wt/vp1-t01a, -t01b, -t01c from p2/vp1 head; each gate: just check, then just gate on its own test files plus test_web_create.py and test_create_ui.py; no pg gate (no adapter touched)
2. orch: merge in order T01a, T01b, T01c (all review full). Expect NO conflict: each writes only under its own markers; the shared import edits (RaiseRequisition import, ENVELOPE) are byte-identical in the three. Any conflict in create_ui.py or test_create_ui.py is only at marker lines: keep all three sides
3. after the merges: orch runs just check, just gate (whole), just gate-pg on packages/tl-web/tests packages/tl-tui/tests/test_create_ui.py, bash dev/demos/P2-VP1.sh (clause 4 = T01a)
4. r3 (DONE round): increment report <= 80 lines from this file, AGENTS.md row for the tl-web create forms, README table update, learnings; 88 with REPORT. Security review row for W1 belongs to the wave, not this increment (plan Sec rows S1-S7 later)
5. PHOTO-1a stays blk until the owner's APPROVALS line and ADR-0033 decision 7; do not stage
## REFS
Tickets: docs/tickets/P2-VP1/T01a-labour-form.md, T01b-material-form.md, T01c-general-form.md. Spec S1 and report: S1-create-ui.md, docs/reports/P2-VP1/S1.md.
Interface: packages/tl-tui/src/tl_tui/create_ui.py (CreateUi, CREATE_UI, shared fields, markers); routes packages/tl-web/src/tl_web/create.py; tests packages/tl-web/tests/test_web_create.py (labour, patterns), conftest.py (ReqWorld, req_world_ro, labour fixture); pins packages/tl-tui/tests/test_create_ui.py (EXPECTED_ROWS, VALID_ANSWERS under markers).
Disjointness: T01a owns conftest.py, test_web_create.py, test_web_create_walk.py, dev/demos/P2-VP1.sh, packages/tl-web/README.md. T01b and T01c own only their own new test file, report, and marker lines in create_ui.py and test_create_ui.py. Git merge of the three was simulated with git merge-file: clean.
Haiku checklist run on the real interface: all 7 yes for T01a/b/c (<= 6 files, interface in tree, tests named, <= 400 lines, no engine row, no schema/dependency, reviewable from diff).
## TRAPS
uv sync after any pyproject edit; tl-web tests are SQLite only, Postgres only by the demo (D-r3h: no account lacks requisitions.view there).
The real table is no longer empty after T01: tests that need "no row" patch present.CREATE_UI to {} (done for the two S1 tests); a new test that counts buttons must use the labour fixture (isolated table).
Material submit needs a materials.ProjectItem: tests make one with req_world.reqs.record("materials.ProjectItem", key). General submit needs GeneralRequisitionType (loaded by awp.editions in req_world); T01c reports if not.
