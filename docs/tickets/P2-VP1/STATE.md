# P2-VP1 STATE  r=1 base=8721ad31 C=0 ck=0 gate=n/a wt=/home/user/wt/p2-vp1
## BOARD
S1 p stg f - spec S1-create-ui.md; CREATE_UI, new/{command}, req and WO pages
T01 t todo f - three req forms; staged only after S1 merged (see NEXT 3)
T02 t stg l - tl-api dep; provided test committed
PHOTO-1a p blk f - held: owner APPROVALS line, ADR-0033 decision 7
## DEC
D1 2026-12-08 owner accepted ADR-0033 decision 8 (CREATE_UI forms from command models); rest of ADR proposed
D2 2026-12-08 owner Q7: keep EXIF GPS as uploaded; Q1 Models (lite); Q4 requisitions, punch, RFI, inspection
D3 2026-12-08 r1 S1 ships CREATE_UI empty; the labour row is a test-only worked example (labour_row() in test_web_create.py); T01a promotes it. Why: tickets copy a tested row, S1 stays framework only
D4 2026-12-08 r1 one command, several forms: CREATE_UI key is (command, variant); RaiseRequisition has variants labor, material, general; variant travels as a form field, not in the path
D5 2026-12-08 r1 requisition and work order logs offer no row actions (no ACTION_UI rows); write actions stay CLI, API, TUI until REQ-3
## SEC
(none yet; plan Sec rows S1-S7 belong to later waves)
## OPEN
Q1 ADR-0033 revision for external model files needs owner read before acceptance raised orch
Q2 hidden project rule: S1 answers the 404 page when the person holds no module view word on the project, before the command's own word; ADR-0033 d8 says own word is the only gate. Default stands unless orch objects needs orch raised r1
Q3 material form in T01b carries exactly one line (item, qty, unit); no repeated-lines kind in W1 (EditRequisition adds lines). Also whether the item pick is a record kind: decide when staging T01b needs orch raised r1
## NEXT
1. orch: dispatch S1 (builder, worktree /home/user/wt/vp1/s1, branch p2/vp1-s1-create-ui) and T02 (workflow, /home/user/wt/vp1/t02); heavy slots 2 of 3
2. orch: merge T02 after gate and lite review (touches pyproject and uv.lock only); S1 merges after full review
3. r2 (after S1 merged): run the Haiku checklist on the real interface; stage T01a labour (promote labour_row(), add demo clause 4), T01b material, T01c general, each review full; answer Q3 first
4. r2: if S1 returns 2s or gr, re-spec; the hidden-project rule (Q2) is the likeliest point of change
5. later: close round updates AGENTS.md row for tl-web create forms and the P2-VP1 README table
## REFS
Spec S1: docs/tickets/P2-VP1/S1-create-ui.md. T02: docs/tickets/P2-VP1/T02-tl-api-dependency.md, provided test docs/tickets/P2-VP1/provided/test_declared_dependencies.py (copy byte for byte to packages/tl-api/tests/).
Design: docs/adr/0033 decisions 8, 11; tranche plan section 5 rows W1, FIX-1. Patterns: packages/tl-web/src/tl_web/{actions.py,present.py,pages/items.py,pages/rfis.py}; req text tl_tui/requisition_text.py, work_order_text.py; reads route packages/tl-api/src/tl_api/routes/requisitions.py; world tl_testkit.requisitions.req_world; API rig packages/tl-api/tests/test_api_requisitions.py.
Web test world has no requisitions; S1 builds its own (req_world), P123 only.
## TRAPS
uv sync is needed after the pyproject edit or T02's test reads stale metadata.
tl-web tests are SQLite only (conftest docstring); Postgres is exercised by the demo only.
test_web_reads_mirror pins MIRRORS at 55; test_web_imports pins PAGE_MODULES; both change in S1.
D-r3h (P2-I4.sh): no account lacks requisitions.view in that demo ledger, so the demo cannot show a word refusal; the tests do.
