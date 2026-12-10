# P2-SCH2 STATE  r=1 base=1a62d0ee C=0 ck=0 gate=n/a wt=/home/user/wt/p2-sch
## BOARD   (r1: plan, S1, S2, T01-T09 written at fb3e405d; S1 and T02 dispatched; branches below start from the p2/sch head = the st@ commit)
S1 p disp f - schema, setting, words, projector, registry reads; needs APPROVALS (95)
T02 t disp f - certified_csv.py column lists + CSV guard; no dependency
S2 p todo f - command, rules, ScheduleWorld.certify, hook stubs, deps+lock; waits S1
T01 t todo f - certified.py views; waits S2, T02
T03 t todo f - routes: list + header; waits T01
T04 t todo f - routes: activities + relationships, JSON+CSV; waits T01
T06 t todo f - CLI group tl certified (reads + certify); waits T01
T05 t todo f - MCP four read tools; waits T01; closed until orchestrator lists
T07 t todo f - walking test five readers (routes); waits T03 T04
T08 t todo f - demo script and driver; waits T04 T06
T09 t todo l - docs, reference, runbook, README, AGENTS row; waits T08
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
## SEC
(none yet; rows named in README "Security rows")
## OPEN
Q1 "certified on 2026-03-01" = day certified (default) or latest data date on or before; default applied needs owner raised r1
Q2 may a mistaken certification be withdrawn (default no; certify again) needs owner raised r1
Q3 how the reporting tool signs in (default service account with viewer role; agents closed) needs owner raised r1
Q4 is the 17-column activity list enough (default yes; no late dates, free float, constraints, codes, UDFs) needs owner raised r1
Q5 display tail next after C3 (default yes, P2-SCH3 with plan check) needs owner raised r1
Q6 orchestrator: add the one line listing CERTIFIED_MCP_ACTIONS to tl_mcp/identity.py after T05 merges (agents stay closed until then) needs orch raised T05
Q7 orchestrator: layering or import-cycle test failing on tl_mod_schedule importing tl_api is an escalation, not a workaround needs orch raised S2
## NEXT
1. Orchestrator: signed APPROVALS for S1 (schema/setting/words) before it merges; dispatch S1 (piece) and T02 (one-ticket workflow) now; both disjoint.
2. r2 after S1 and T02 merge: re-read S2 against merged S1 names; dispatch S2 alone (builder; touches pyproject and uv.lock once).
3. r3 after S2 merges: re-read T01 against merged code; dispatch T01.
4. r4: T03, T04, T06 as one workflow (route tickets both regenerate route_order.txt and openapi.json; second to merge regenerates, code 131).
5. r5: T05, T07, T08 workflow. r6: T09. Then 88: whole-suite gate, gate-pg on schedule, tl-api, tl-mcp, tl-cli dirs touched, demo both adapters, security review on the Sec rows.
6. Pins to union after each merge: settings count, access words, offline classes, DDL/generate, route order, openapi, test_auth_review; `just gen` last.
7. After DONE: plan P2-SCH3 (display tail) in its own round.
## REFS
Plan `docs/tickets/P2-SCH2/README.md`; pieces `S1-certification-schema.md`, `S2-certify-command.md`; tickets `T01`..`T09`. Roadmap `docs/build-spec/roadmap-2026-12-10.md` row 1, Open S1-S3. Patterns: tl-mod-qr (`module.py` row type, `routes.py`), `tl_api/routes/punch.py:_view_reader`, `tl_cli/xer.py` publish, `dev/demos/P2-PUNCH.sh`, `docs/tickets/P2-QR/` plan shape. Module code read-only in r1: `packages/tl-modules/schedule/src/tl_mod_schedule/{registry,views,resolver,compare,module}.py`. Worktrees `/home/user/wt/sch/<id-lowercase>`.
## TRAPS
Postgres runs the slow adapter: test settle with the real typed_store. `uv.lock` only in S2. Two route tickets share generated pins. A frozen valid-time baseline never grows (see P2-PUNCH D19). Do not widen the six existing commands' access.
