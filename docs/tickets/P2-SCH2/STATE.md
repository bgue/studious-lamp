# P2-SCH2 STATE  r=8 base=0713afe6 head=0b606ab7d C=4 DONE ck=1 gate=pass wt=/home/user/wt/p2-sch
## BOARD   (r8 final: every item merged; p2/sch head 125e62f9b, p2/vp2 merged in at 3dac73f5b)
S1 p mrg f ac2e98d schema, setting, words, projector, reads; APPROVALS 572d1029
T02 t mrg f 3f56a96 CSV column lists + writer, 17 tests
S2 p mrg f 711bfa3 command, rules, helper, hook stubs, deps+lock; APPROVALS written
T01 t mrg f c681aa0 certified.py views; 12 sq, 23 pg (author)
T06 t mrg f b936a93 tl certified ls show activities relationships certify
T04 t mrg f 010f933 tables JSON+CSV; 409 typed_rows_missing
T03 t mrg f e774968 routes list+header; 9 tests; no deviations
T05 t mrg f bfef430 four MCP read tools; registered, agents closed (D23)
T06b t mrg f c2663c6 ls --limit/--offset + footer (D22)
T07 t mrg f 03bc6b3 five readers walk; admin reads by platform rule (D25)
T08 t mrg f 6d4cd9d demo script+driver; demo PASS both adapters
T09 t mrg l 125e62f docs; BLOCKED label corrected to done (VP2 fixes merged)
## DEC
D1 2026-12-10 certification = new record `schedule.Certification`, key MAIN#C<n>, insert-only, no state; "current" derived (highest number per schedule+kind), "past" = the rest; no supersede event; S1 S2
D2 2026-12-10 certifiable snapshot states: Published and Superseded only (not Valid, Void, Invalid); one snapshot may hold several kinds; same snapshot+kind while current refused; S2
D3 2026-12-10 kinds from setting `schedule.certification_kinds` (list; default baseline, update, recovery; platform/company/project; at most 12); stored kind survives later removal; roadmap S2; S1
D4 2026-12-10 words: `schedule.certify`=controller (superuser, document controller derives it; no chain; roadmap S1), `schedule.view`=read; command not proposable, excluded:reserved; S1 S2
D5 2026-12-10 "on a date" = day certification made, UTC, end of that day (certified_at), not data date; owner Q1 asks; S2 certified_rules.in_force_on
D6 2026-12-10 read routes live in the module package (`routes_certified*.py`), declared on ModuleSpec hooks like tl-mod-qr; no tl-api, tl-mcp or tl-cli source edit; deps fastapi, mcp, typer added once in S2, tl-api not declared
D7 2026-12-10 route guard action `schedule.certified.read` (on no agent list, as qr.read) then word schedule.view on project; agents closed; MCP tools closed until orchestrator lists CERTIFIED_MCP_ACTIONS in identity.py
D8 2026-12-10 paging: default 1000, max 5000, over = 422 never clamped; JSON total+next_offset; CSV X-Total-Count X-Offset X-Row-Count X-Next-Offset; offsets stable (immutable); README
D9 2026-12-10 no new error class, no tl_api/errors.py row: reuse SnapshotStateError, InvalidScheduleError, ScheduleNotFoundError; one 404 text "no such certified schedule"
D10 2026-12-10 CSV text cells starting = + - @ tab CR get a leading apostrophe (names come from any signed-in uploader); numbers never; T02
D11 2026-12-10 days = hours / own calendar day (8 if unknown), 2 dp, as compare does; relationship lag stays in hours (P6 lag calendar not in the file); T01
D12 2026-12-10 display tail (text Gantt, comments; roadmap-2026-11-07 row 5, 3 pieces + 8 tickets) not in this slice: planned as P2-SCH3 after C3 with its own plan check
D13 2026-12-10 9 tickets + 2 pieces: under the 10-ticket line, no PLANCHK
D14 2026-12-10 `certified_at` = `iso_utc(event.effective_at)` not recorded_at (equal in production; tests and demo place days with effective_time; replay unchanged); one projector line in S2; no schema change
D15 2026-12-10 S1 open Qs answered: record_id stays required in the schema, payload omits it as punch does (if append refuses it, S2 stops: optional is a schema change, 95); kinds list bound 12 enforced in the handler (first 12 words count)
D16 2026-12-10 list `schedule` filter: unknown or other-project code = the one ScheduleNotFoundError("no such certified schedule"), not an empty list (hides like the header); status derived in Python per schedule group over an unpaged list_certifications (cap 500 a schedule); T01, T03 to inherit at r4
D17 2026-12-10 S2 deviations accepted: FineCommand row (text word + meta; six coarse rows unchanged); in_force_on compares UTC dates of certified_at; ScheduleWorld.certify(at=, who=, check=); extra pinned lists fixed in S2 (RetireModel/RetireScope in controller test); S2 report
D18 2026-12-10 r4 T01 deviations accepted: calendar_name None for a NULL or unknown calendar (empty CSV cell); headers' activities_path/relationships_path use the bare project key (= route {project}, answers the T01 question: keep); ValueError from certified.py for limit, offset, status, as_of (routes map as_of to RequestValidationError 422, limits are Query bounds); T01 commit a095dd90d trailer names the wrong model line: accepted, not rewritten
D19 2026-12-10 r4 pair T04+T06 (T03 shares route_order, openapi, test_module_hooks_api with T04; T06 shares nothing). T04 defines Ctx and Reader and adds the `schedule.certified.read` pin; T03 imports them, so T03 waits T04 and has no second pin edit. Cross-project tests use a reader of another project (ScheduleWorld.certify is BASE-scoped)
D20 2026-12-10 r5 T04 facts carried: Ctx Reader Limit Offset Format READ_ACTION are public in routes_certified_tables.py; TypedRowsMissingError = 409 typed_rows_missing; agents refused certify (AGENT_MAY_NOT, D7 pin accepted); no shipped role lacks schedule.view for user and document_controller, so a no-word test patches module_roles._derived for one holder (nina); no table change; T03 T07 T08 re-read
D21 2026-12-10 r5 MCP tools: agents hold no module word; the closed `mcp.<tool>` authorizer plus guarded() is the only entry check (T05 ticket line on schedule.view removed); CERTIFIED_MCP_ACTIONS a frozenset like FORMS_MCP_ACTIONS; T05 may add the four names to the pinned sets in test_mcp_server.py and test_module_tool_hooks.py (rule 12)
D22 2026-12-10 r5 T06 answers: footer line on table format only: accepted; certify prints the stored (lower-cased) kind: accepted; `ls` has no paging and cuts at 1000 silently: not accepted, a small ticket T06b makes `ls` print a footer or take --limit/--offset (r6, with T08)
D23 2026-12-10 r6 orchestrator ruling (supersedes the "until listed" half of D7, D21, Q6): `CERTIFIED_MCP_ACTIONS` is NOT added to identity.py; agent tokens stay closed to certified schedules (owner default Q3, Q9); T05 tools registered but unreachable by agents; reporting reads through an ordinary account holding schedule.view (service account, viewer role). T07 proves refusal (routes 403 before lookup; MCP real authorizer refuses, set disjoint from MCP_ACTIONS); T08 clause 8 and README demo 8 rewritten; T09 told. README Approvals line removed
D24 2026-12-10 r6 T03 and T05 carried, no deviations: T03 list+header 9 tests (pin lines in route_order, openapi regenerated, nina patch as T04); T05 default harness is open so closed-ness tested with an authorizer; reads return `certified.py` models; refusal text has the SDK prefix `Error executing tool <name>:`; two-ticket fit: T06b+T08 now (T08 is the T09 gate), T07 with T09 r7
D25 2026-12-10 orch T07 finding: a company admin reads certified schedules by the platform rule (`effective_roles` step 2, an admin holds every module word); the ticket line 'admin is not clearance' withdrawn; test flipped to 200, no production change. T08 accepted: only report tail (both backends) and F2 (clause 8 checks the denial record, not the text `not allowed`).
D28 2026-12-10 r8 close-out: report `docs/reports/P2-SCH2.md`, learnings L-P2-SCH2-1..4, README table final (T06b added); gate lines in the report left for the orchestrator
D26 2026-12-10 orch DONE gate: `Certification.Made` carries `record_id` (handler two-step append, permits pattern); supersedes D15 and the S2 ticket line that says the payload omits it.
D27 2026-12-10 orch DONE gate: certify row has no delegation meta (in-tree rule), mark in tests/tools/delegation_marks.toml; agents stay refused. Whole-suite gate PASS, gate-pg 560 PASS, demo both adapters PASS at head.
## SEC
F1 MD open Agents can read certification headers (kind, note, hashes, data date) through `GET /events` and `/stream` (platform rule: events are open to agents unless a type is confidential; schedule declares none). Not P2-SCH2 code. Orchestrator: accepted as a platform finding; owner to decide with Q9 (fix = hide `Certification.Made` via the `confidential` hook, a core change).
F2 LO accepted generic reads give key and title only; `lake_query` already exposes silver activity tables (old); `tl certified` CLI reads the DB with no word check as `tl xer` does (shell needed).
F3 LO accepted agent 403 text differs from the person 403 text; nothing sensitive.
F4 LO accepted `number: int` unbounded on the table routes (404 anyway); header route bounds it.
F5-F7 LO accepted bounded slicing in Python; `sim-*` back-dating is the platform rule; concurrent certify number clash is caught by the unique index (response mapping not checked).
## OPEN
Q9b the events feed shows certification headers to agent tokens (SEC F1); owner decides with Q9 whether to hide `Certification.Made` from agents needs owner raised r7
Q1 "certified on 2026-03-01" = day certified (default) or latest data date on or before; default applied needs owner raised r1
Q2 may a mistaken certification be withdrawn (default no; certify again) needs owner raised r1
Q3 how the reporting tool signs in (default service account with viewer role; agents closed) needs owner raised r1
Q4 is the 17-column activity list enough (default yes; no late dates, free float, constraints, codes, UDFs) needs owner raised r1
Q5 display tail next after C3 (default yes, P2-SCH3 with plan check) needs owner raised r1
Q6 closed r6: ruling D23 = agents stay closed, tools not listed (was: list after T05)
Q9 should agent tokens ever read certified schedules (default no: closed; the four MCP tools exist, no agent reaches them; reporting signs in as a service account with a viewer role; adding CERTIFIED_MCP_ACTIONS to identity.py is a one-line owner-approved change) needs owner raised r6
Q7 closed r3: no layering failure in S2. Q8 closed r3: APPROVALS line written.
## NEXT
1. Orchestrator: whole-suite gate and gate-pg on the touched directories (schedule, tl-api, tl-mcp, tl-cli); fill the two gate lines in the report.
2. Orchestrator: STATUS line in `docs/reports/STATUS.md`.
3. Orchestrator: merge p2/sch to p2/vp2.
4. Supervisor: plan P2-SCH3 (display tail) in its own round, with a plan check; owner Qs Q1 to Q5, Q9, Q9b, S3 go to the owner from the report.
## REFS
Plan `docs/tickets/P2-SCH2/README.md`; pieces `S1-certification-schema.md`, `S2-certify-command.md`; tickets `T01`..`T09`. Roadmap `docs/build-spec/roadmap-2026-12-10.md` row 1, Open S1-S3. Patterns: tl-mod-qr (`module.py` row type, `routes.py`), `tl_api/routes/punch.py:_view_reader`, `tl_cli/xer.py` publish, `dev/demos/P2-PUNCH.sh`, `docs/tickets/P2-QR/` plan shape. Module code (read r1): `packages/tl-modules/schedule/src/tl_mod_schedule/{registry,views,resolver,compare,module}.py`. Worktrees `/home/user/wt/sch/<id-lowercase>`. T01 report `docs/reports/P2-SCH2/T01.md`.
## TRAPS
Postgres runs the slow adapter: test settle with the real typed_store. `uv.lock` only in S2. Two route tickets share generated pins. A frozen valid-time baseline never grows (see P2-PUNCH D19). Do not widen the six existing commands' access. The schema pin run is about 11 minutes (S1). `just gate <path>` runs a single file. Tickets state worktree `/home/user/wt/sch/<id>`, the harness may use `/home/user/wt/<id>` (T02). `just gate` over many paths took about 27 minutes (S2): use the longest background timeout. A new command or hook ref moves pinned lists in tl-api, tl-mcp, tl-cli tests (S2 fixed them; T03 to T06 add routes, tools, CLI: run those files first). A ticket's harness path may differ from the ticket text (T01 ran in /home/user/wt/t01). One other Postgres gate runs on the box: author runs `just gate-pg` only on the new test file. A fresh worktree needs `uv sync --all-packages` before pyright resolves fastapi (T04). T03 and T05 touch no shared generated pin except T03's route_order and openapi. The default MCP test harness allows every action: a closed-ness test needs the real authorizer (T05, T07). Two `Cast` helpers exist (test_api_certified.py, test_api_certified_tables.py): copy, do not import.
