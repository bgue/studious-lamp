# P2-VP1 STATE  r=4 base=b4b9b4d5 C=3 ck=0 gate=pass wt=/home/user/wt/p2-vp1
## BOARD
S1 p mrg f cf56be7c create UI; 811/811 web+tui, api 65, demo cl1-3, mut 5/5
T02 t mrg l a5a59aa9 tl-api declares tl-mod-requisitions
T01a t mrg f 0d9b4cbe labour row promoted, demo clause 4; review full pass
T01b t mrg f 432a6373 material, one line; item is a plain text id; pass
T01c t mrg f b7c5a04b general; type a choice of three codes; pass
T03 t mrg l 83ec7492 tl-tui, tl-web declare tl-mod-requisitions; full review pass; mrg b4b9b4d5
T04 t stg l a50e747b demo F1 one-liner, T01c docstring, T01c report Commit line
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
D10 2026-12-08 r3 mrg 71c5f074 pushed; a/b marker conflict resolved keeping both sides; 97 green on the merged five files
D11 2026-12-08 orch Q4 YES: T03 lite like T02; Q5 deferred, DEFERRED.md row added (item record pick, later wave)
D12 2026-12-08 r4 gates on b4b9b4d5: just check 0; whole just gate PASS; gate-pg tl-web tests + test_create_ui 805 PASS; demo clauses 1-4 PASS sqlite and postgres. T03 lite reviewer escalated (tl-tui touched), full pass
D13 2026-12-08 r4 security review (stronger tier) of W1 create forms: pass, no HI/MD; F1 LO to T04
D14 2026-12-08 r4 Q4 residual debt (undeclared tl_mod_* imports) kept in DEFERRED.md, row added; no ticket this increment
## SEC
F1 LO closed S1 review: report silent on "nav one line each"; no nav list exists, logs register via PAGE_MODULES; noted in README, T01a report repeats it
F2 LO accepted S1 review: _options uses type:key as value when two types share a key
F3 LO open->T04 T01c review: test_web_create_general.py:3-5 docstring still lists json_message (helper removed)
F4 LO open->T04 T01c review: docs/reports/P2-VP1/T01c.md:3 Commit line is a placeholder
F5 LO open->T04 security review (was F1 there): dev/demos/P2-VP1.sh:272 unknown-project check posts variant=nosuch, gets the missing-row 404, never reaches the project check; send variant=labor
## OPEN
Q1 ADR-0033 revision for external model files needs owner read before acceptance raised orch
Q2 hidden-project rule (404 before the command's own word): stands as implemented, S1 merged; ADR-0033 d8 wording to follow in the ADR revision needs orch raised r1
Q4 closed r4: T03 merged. Residual undeclared tl_mod_* (tui awp; web awp, correspondence, documents, materials) pinned as debt in the T03 tests; DEFERRED.md row added r4; no action here
Q5 closed r3: DEFERRED.md row (record pick for the item id, later wave); no action here
## NEXT
1. orch: dispatch T04 alone (lite, one slot): worktree /home/user/wt/t04, branch p2/vp1-t04-demo-and-doc-fixes from p2/vp1 head; gate: just check, just gate packages/tl-web/tests/test_web_create_general.py (tee .gate/summary.txt); implementer runs bash dev/demos/P2-VP1.sh, clause 3 must PASS with variant=labor
2. orch: merge T04 (--no-ff) when P; then rerun bash dev/demos/P2-VP1.sh (sqlite, postgres) and just check; no whole gate needed (one docstring, one shell line, one report line)
3. DONE round (fresh supervisor, loads throughline-docs): docs/reports/P2-VP1.md (<= 80 lines from this file), AGENTS.md row for the tl-web create forms, packages/tl-web/README.md and tl-tui README table, learnings (T02 report: bare uv sync strips workspace packages, use uv sync --all-packages); F3, F4, F5 closed by T04, record fixed@sha in SEC; 88 with REPORT
4. Security review row for W1 belongs to the wave; this increment's review is done (D13)
5. PHOTO-1a stays blk until the owner's APPROVALS line and ADR-0033 decision 7; do not stage
## REFS
Tickets: T04-demo-and-doc-fixes.md (staged r4), docs/tickets/P2-VP1/T01a-labour-form.md, T03-ui-dependencies.md (provided tests provided/test_declared_dependencies_{tui,web}.py), T01b-material-form.md, T01c-general-form.md. Spec S1 and report: S1-create-ui.md, docs/reports/P2-VP1/S1.md.
Interface: packages/tl-tui/src/tl_tui/create_ui.py (CreateUi, CREATE_UI, shared fields, markers); routes packages/tl-web/src/tl_web/create.py; tests packages/tl-web/tests/test_web_create.py (labour, patterns), conftest.py (ReqWorld, req_world_ro, labour fixture); pins packages/tl-tui/tests/test_create_ui.py (EXPECTED_ROWS, VALID_ANSWERS under markers).
Disjointness: T01a owns conftest.py, test_web_create.py, test_web_create_walk.py, dev/demos/P2-VP1.sh, packages/tl-web/README.md. T01b and T01c own only their own new test file, report, and marker lines in create_ui.py and test_create_ui.py. Git merge of the three was simulated with git merge-file: clean.
Haiku checklist run on the real interface: all 7 yes for T01a/b/c (<= 6 files, interface in tree, tests named, <= 400 lines, no engine row, no schema/dependency, reviewable from diff).
## TRAPS
uv sync after any pyproject edit; tl-web tests are SQLite only, Postgres only by the demo (D-r3h: no account lacks requisitions.view there).
The real table is no longer empty after T01: tests that need "no row" patch present.CREATE_UI to {} (done for the two S1 tests); a new test that counts buttons must use the labour fixture (isolated table).
Material submit needs a materials.ProjectItem: tests make one with req_world.reqs.record("materials.ProjectItem", key). General submit needs GeneralRequisitionType (loaded by awp.editions in req_world); T01c reports if not.
