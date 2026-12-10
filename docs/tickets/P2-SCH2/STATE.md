# P2-SCH2 STATE  r=5 base=d01dc941 C=2 ck=1 gate=n/a wt=/home/user/wt/p2-sch
## BOARD   (r5; merged: S1 ac2e98d, T02 3f56a96, S2 711bfa3, T01 c681aa0, T06 b936a93, T04 010f933; p2/sch head d01dc941)
S1 p mrg f ac2e98d schema, setting, words, projector, reads; APPROVALS 572d1029
T02 t mrg f 3f56a96 CSV column lists + writer, 17 tests
S2 p mrg f 711bfa3 command, rules, helper, hook stubs, deps+lock; APPROVALS written
T01 t mrg f c681aa0 certified.py views, calendar_names; g0 12 sq, 23 pg (author); orch runs pg leg at DONE
T04 t mrg f 010f933 tables JSON+CSV; owns Ctx Reader Limit Offset READ_ACTION; g0 f 2; 409 typed_rows_missing
T06 t mrg f b936a93 tl certified ls show activities relationships certify; g0 f 1
T03 t disp f - routes list+header; re-read r5 (Ctx Reader Limit Offset, nina patch, D16 D20)
T05 t disp f - MCP four read tools; Q6 default applied; re-read r5 (no word check, pins listed, D21)
T07 t stg f - walking test five readers; waits T03; r5 notes (no per-project word, D20)
T08 t stg f - demo script and driver; ready (T04 T06 mrg), held by the 2-item cap; r5 notes
T09 t stg l - docs; waits T08
T06b t todo l - `ls` footer or paging (D22); spec at r6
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
## SEC
(none yet; rows named in README "Security rows")
## OPEN
Q1 "certified on 2026-03-01" = day certified (default) or latest data date on or before; default applied needs owner raised r1
Q2 may a mistaken certification be withdrawn (default no; certify again) needs owner raised r1
Q3 how the reporting tool signs in (default service account with viewer role; agents closed) needs owner raised r1
Q4 is the 17-column activity list enough (default yes; no late dates, free float, constraints, codes, UDFs) needs owner raised r1
Q5 display tail next after C3 (default yes, P2-SCH3 with plan check) needs owner raised r1
Q6 closed r5: orchestrator rule = default (build the read tools now). After T05 merges the orchestrator adds `| CERTIFIED_MCP_ACTIONS` in tl_mcp/identity.py (agents closed until then) needs orch raised T05
Q7 closed r3: no layering failure in S2. Q8 closed r3: APPROVALS line written.
## NEXT
1. Orchestrator: merge T03 and T05 when P (T03 gate: ruff, pyright, `--compat`, `just gate` on test_api_certified.py + test_module_hooks_api.py; T05: test_certified_mcp.py + test_mcp_server.py + test_module_tool_hooks.py), then Q6 line in identity.py.
2. r6: T08 (demo) + T06b (ls footer); T07 once T03 is merged. T07 and T08 carry r5 notes. Then r7 T09.
3. Then 88: whole-suite gate, gate-pg on schedule, tl-api, tl-mcp, tl-cli dirs touched, demo both adapters, security review on the Sec rows.
4. T03 and T05 both inherit D16 (unknown schedule filter = the one not-found text); T05 rows from certified.py models; limit above 5000 refused, never clamped.
5. Pins to union after each merge: settings count, access words, offline classes, DDL/generate, route order, openapi, test_auth_review; `just gen` last.
6. After DONE: plan P2-SCH3 (display tail) in its own round.
## REFS
Plan `docs/tickets/P2-SCH2/README.md`; pieces `S1-certification-schema.md`, `S2-certify-command.md`; tickets `T01`..`T09`. Roadmap `docs/build-spec/roadmap-2026-12-10.md` row 1, Open S1-S3. Patterns: tl-mod-qr (`module.py` row type, `routes.py`), `tl_api/routes/punch.py:_view_reader`, `tl_cli/xer.py` publish, `dev/demos/P2-PUNCH.sh`, `docs/tickets/P2-QR/` plan shape. Module code (read r1): `packages/tl-modules/schedule/src/tl_mod_schedule/{registry,views,resolver,compare,module}.py`. Worktrees `/home/user/wt/sch/<id-lowercase>`. T01 report `docs/reports/P2-SCH2/T01.md`.
## TRAPS
Postgres runs the slow adapter: test settle with the real typed_store. `uv.lock` only in S2. Two route tickets share generated pins. A frozen valid-time baseline never grows (see P2-PUNCH D19). Do not widen the six existing commands' access. The schema pin run is about 11 minutes (S1). `just gate <path>` runs a single file. Tickets state worktree `/home/user/wt/sch/<id>`, the harness may use `/home/user/wt/<id>` (T02). `just gate` over many paths took about 27 minutes (S2): use the longest background timeout. A new command or hook ref moves pinned lists in tl-api, tl-mcp, tl-cli tests (S2 fixed them; T03 to T06 add routes, tools, CLI: run those files first). A ticket's harness path may differ from the ticket text (T01 ran in /home/user/wt/t01). One other Postgres gate runs on the box: author runs `just gate-pg` only on the new test file. A fresh worktree needs `uv sync --all-packages` before pyright resolves fastapi (T04). T03 and T05 touch no shared generated pin except T03's route_order and openapi.
