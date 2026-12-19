# P2-RT1 STATE  r=7 base=e97d07705 C=C4 ck=0 gate=pass wt=/home/user/wt/p2-rt1
r1 plan, five piece specs. r2: S1, S2 (C1). r3: S3 (C2). r4: S4, S5 (C2b). r5: T0a, T3, T4, web tickets re-cut. r6: T5c cut (D40). After r6 (orchestrator): T5c1, S7, T5c2, S8, S9 merged (C3). r7 DONE round (docs only): report, learnings, STATUS, READMEs, DEFERRED.
## BOARD   (r7: verified against git log at e97d07705; all merged first-parent)
S1 p mrg f 381e91a2e route format, package fixture, concrete-pour v1
S2 p mrg f 6fe52d7e0 schema route and assign, workflows, ten words
S3 p mrg f 96e2cd387 handlers, readiness, doer set; 5/5 mutants
S4 p mrg f 15daa5571 read layer, subject rows, walk harness; g 1679 sq, pg 400
S5 p mrg f f88eab727 awp source interface, traveler credit source; 5/5 mutants
S6 p mrg f 2540ce2f6 interim security fixes F1 to F4 (feed cards, clean text, one live traveler per item)
T0a t mrg f 5dfd8a03b five GET read routes; 748 passed
T0b t mrg f dd28f789b WebReadClient five methods, mirror 63 to 68
T1a t mrg f 1b57c8ece web traveler list and detail pages (D38)
T1b t mrg f 131cada36 web record-step POST (quantity only, D32)
T2a t mrg f 5996c42b2 web my-work and assignment pages
T2b t mrg f ca3e08ace web offer, accept, done POSTs (D39)
T2c t mrg f a3371846c web confirm page and POST
T3 t mrg f 1a41b6bf5 scan card of a traveler (D28); 28 tests
T4 t mrg f 953b58d21 tl traveler, tl assign reads (D26, D30)
T5a t mrg f e5c49d3ca seed section route (D37); 9 tests
T5b t mrg l 8f08c7ecd dev/demos/P2-RT1.sh and its text test
T5c1 t mrg f 08c663fd1 driver core (p2_rt1_world.py, p2_rt1_demo.py), clauses 1 to 4 (D43)
T5c2 t mrg f 3a63d1fce clauses 5 to 8 in p2_rt1_demo_b.py and _c.py (D44)
S7 p mrg f 09128a12c forms.Template.form_code; route evidence matches by code (D42, Q8)
S8 p mrg f 366d2ca4a pin fixes: agent count +11, hidden SQL alias shorter, CI shard rows
S9 p mrg f fbb363559 pin fixes: module roles snapshot, webhook scenario rows
## DEC
D1 2026-12-15 publish refuses unbuilt route keys and dials other than controlled (plan check F12; ADR d6, d8); S1 spec
D2 2026-12-15 credit weights sum to 100 when any step names credit; a step with no credit earns nothing; S1 spec
D3 2026-12-15 read layer (`views` of route and assign) moves into S4 (security filter; web, QR, CLI all read through it); each surface ticket adds its walk row with S4's harness; README, S4 spec
D4 2026-12-15 offline class: route.Traveler draft_only, assign.Assignment none (ADR d9, d16); S2 spec
D5 2026-12-15 the assignment lines are a projection table, so views and the hidden filter can join; S2 spec
D6 2026-12-15 step `ready` is computed on read, never stored; the stored enum keeps all eight words (ADR d10, d11); S2, S3 specs
D7 2026-12-15 ConfirmRefused fails the attempt and opens the next; an inspection step's state is derived from its inspection; S2, S3 specs
D8 2026-12-15 traveler moves to Complete in the unit of the last confirm; Closed and Void have no command in RT-1; S3 spec
D9 2026-12-15 RT-1 assignment step lines name one traveler (`traveler_id` column), so the confidentiality subject is one column and hop 2 reaches the scope item; S2, S3, S4 specs
D10 2026-12-15 progress denominator = included steps that carry credit; a `when`-excluded step does not lower the percent; S5 spec
D11 2026-12-15 a scope item claimed by a traveler refuses manual credit (one credit path per item); S5 spec
D12 2026-12-15 no PLANCHK in r1: plan check F1 to F20 answered in the spec; 5 pieces and 5 tickets (about 10); owner defaults RQ1 to RQ6 apply (ADR-0040 accepted 2026-12-15)
D13 2026-12-15 conflict rule W1: S1 and S2 touch generated files and pinned lists only in common; if they conflict at merge S2 merges first, S1 regenerates (phrase 131)
D14 2026-12-15 `when` leaf names are dotted lower-case names, not checked against the subject schema in RT-1; S1 may add two public functions to `tl_core/forms/rules.py`, nothing else
D15 2026-12-16 ruling 1: gate lines naming a path that does not exist fixed (S1 `tests/forms` to `test_forms_*.py`; S4 drops `tl-core/tests/test_confidentiality.py`, pin is `tests/confidentiality/test_core.py`; S5 names its two created test files as pinned); checked with ls; S1, S3 to S5 specs
D16 2026-12-16 ruling 2 and 3: a piece's gate also names the tests that enumerate what the diff touches, and the builder runs them and names them in the report; S3 gate gains the module-hook, offline, conformance, guards, role-seam tests and `NO_COMMANDS` loses assign and route; S3 to S5 specs, TRAPS
D17 2026-12-16 Q3 settled by reading: `run_nested_command` runs `PlanInspection` (`propose_inspection`, word user) with `holder` so `quality.inspection.plan` is checked; a refusal rolls the unit back; S3 keeps its step-zero test and Blocked trigger; S3 Built facts
D18 2026-12-16 `assign` depends on `tl-mod-route` (cross-stream confirm needs the route checks); `uv.lock` +2 lines accepted; S3 deviation 2; S4, S5 specs
D19 2026-12-16 all eleven RT-1 commands carry `delegation: excluded:reserved` for RT-1, reopened with the agent propose-tools piece in RT-2a; DEFERRED row; S4 agent walk
D20 2026-12-16 F3: `_LIVE_SQL` in route `handlers/create.py` ignores the viewer, so a hidden traveler answers `traveler_exists`; fix goes into S4 (unknown-id text; test); S4 spec
D21 2026-12-16 `RecordStep` with photo evidence stays at the 72 h base window in RT-1; 168 h only for the three Raise commands; DEFERRED row
D22 2026-12-16 Q1 answered: web reads go through `WebReadClient` and a GET route, so ticket T0 (five read routes, `read_routers`, five client methods, gate 8) precedes T1; not in S4 (S4 adds no route and no API file); README R5, T0, T1, T2
D23 2026-12-16 S4 and S5 parallel: S4 owns views, walk world (`tl_mod_assign/walk_world.py`), READMEs, one `create.py` line; S5 owns awp engine, `credit_source.py`, both confirm handlers (recompute call), `route/module.py`, `route/pyproject.toml`; neither edits `testing.py` or a `conftest.py`; no overlap
D24 2026-12-16 S4 statement bound: a page gathers steps, inspections and blocks in at most 5 statements and runs the pure `effective_states` per traveler (`read_effective` is 3 queries, never per row); S4 spec
D25 2026-12-16 S4 pin is `test_hidden_sql_equal_old.py` (`TABLES`, world rows), not `test_core.py` (no count pin there); S5 gate drops `packages/tl-testkit` (no tests dir) and names `test_module_hooks.py`, `test_modules_offline.py`, `test_no_sqlite_imports.py`, the awp progress tests
D20 closed 2026-12-17: fixed in S4 (`create.py` answers `MSG_UNKNOWN` for a traveler the actor cannot read); the security review re-proves it
D26 2026-12-17 `route` and `assign` are not in `IN_TREE_SURFACES` (`tl_core/modules.py`; adding them is a core change and R4 escalation), so a hook ref names only `tl_mod_route.*` / `tl_mod_assign.*` (`_check_ref`). Routes: code in `tl_api/routes/route.py`, `assign.py`, shim `tl_mod_<m>/routes.py` re-exports `router`; web mirror imports `tl_api.routes.*`, never `tl_mod_*` (`test_declared_dependencies`); no dependency added. CLI: code in `tl_mod_<m>/cli.py` (`traveler_app`, `assign_app`; qr precedent). T0a, T0b, T4
D27 2026-12-17 reads closed to agents: guard action is the word (`route.view`, `assign.view`), `AGENT_MAY_NOT` rows (pin); web client uses a `_call_view` helper like `_call_requisitions`; DEFERRED row; T0a
D28 2026-12-17 T3 builds the traveler card only: code to assignment to traveler to item is 3 hops, `_HOPS` = 2, so the code register would list a code on a hidden assignment; no provider means `qr.issue` refuses the type; DEFERRED row; T3, README R8
D29 2026-12-17 each surface ticket keeps its walk in its own test file; none edits `tests/confidentiality/test_rt1_walk.py` (parallel tickets would conflict at its end)
D30 2026-12-17 T4 review is `full` (access word and viewer path), was `lite`
D31 2026-12-17 T0 split: Haiku check item 4 failed (two route files, hooks, mirror, pins, tests over 400 lines); T0a API, T0b mirror
D32 2026-12-19 web pages are plain pages (precedent `pages/models.py`), not logs: a log needs tl_tui text modules (`present.py` is the only importer of tl_tui), a TUI twin outside RT-1. The web records a step by quantity (and the assignment checkbox) only; evidence (form submission, photos) is not on the web: the pour is recorded by CLI, QR card or driver; DEFERRED row added; README R10; T1a, T1b
D33 2026-12-19 web batch cut by page module so no two tickets share a file: T1 to T1a (reads) + T1b (record POST); T2 to T2a (reads), T2b (accept, done, offer), T2c (confirm). Supervisor committed five stub modules (`pages/{travelers,steps,assignments,assignment_acts,assignment_confirm}.py`), their lines in BOTH `PAGE_MODULES` lists, runbook line 8, and five marked blocks in `tests/walk.py` `NO_RECORD_TEXT`; each ticket adds only its own entries (pin `test_web_auth.py::test_every_parameter_route_is_walked_or_named`). Forms and links across tickets use fixed paths
D34 2026-12-19 Q7 settled: the seen fact event ids are read from `WebReadClient.history(<traveler id>)`: `Step.Recorded` events with `payload.step_key` and `payload.attempt` of the line's step; hidden inputs `attempt_<line_no>`, `seen_<line_no>`; ids of traveler and step come from the server's reads, never the body. If a readable traveler's events lack the payload fields: Blocked, then an additive `StepRow` field (S4 view change). T2c
D35 2026-12-19 T5 split in T5a seed (`dev/seed/demo_project/route.py`, ORDER after `progress` so `ORDER[-1] == "models"` holds), T5b script and its text test (before the driver, as P2-MOD3 T7a), T5c driver (eight subcommands: publish create offer record hold confirm credit hidden). Demo people hold no route or assign module grant and `core.py` is untouched: assignee `pnair`, offerer `lhartmann`, inspector `hsato`, confirmer the admin `mokafor`
D36 2026-12-19 security brief for RT-1 written into README (Sec-2, 3, 4, 6 and confidentiality, paths and tests per row); trunk before RT-1 is `bc022cf37` (`git merge-base p2/rt1 p2/mod3`, verified)
S4 facts folded into tickets: evidence ids are checked as the lowest viewer who reads the traveler; a privileged traveler (only named accounts) refuses every id, DEFERRED row; `my_work_today(conn, scope, assignee_id, today)` takes `today`, reads no clock; a list or detail is at most 5 statements; `TravelerRow` has `route_package`; steps carry no fact event ids (Q7)
D37 2026-12-19 T5a (orchestrator, on the implementer's block): the route section creates its own two concrete scope items (commodity concrete, unit m3) through the scope-item command; touches no other section; T5a ticket
D38 2026-12-19 T1a: the assignment checkbox source is the viewer's own line from `WebReadClient.my_work_today`; `StepRow.assignment_key` is display only; T1a ticket
D39 2026-12-19 T2b: the offer page lists every ready step with no inspection; a duplicate is refused on POST by the command (`MSG_STEP_ON_ASSIGNMENT`); DEFERRED row; T2b ticket
D40 2026-12-19 T5c cut in T5c1 (`p2_rt1_demo.py`: World, Api, Web import from `p2_mod3_demo`, dispatcher by argv, clauses 1 to 4) and T5c2 (`p2_rt1_demo_b.py`: clauses 5 to 8, imports World from the first): section 6 item 4 failed (8 clauses, 380 to 450 lines). Mode 5 to 8 without the sibling file exits 2 with a message. T5c1 and T5c2 tickets; T5c stays as the clause list
D41 2026-12-19 driver facts read from the tree: the working traveler is a third one on a scope item the driver makes (`Driver pour slab`, in an IWP made by `ensure_iwp`, because the seeded items are in no IWP and a traveler on an item in none writes no figure, S5); clause 3 offers on it (the seeded first traveler keeps its accepted assignment); clause 4 also records `embeds` (a Done assignment needs a fact on every line, `handle_mark_assignment_done`); offer windows use the server date (`my-work` reads it); QR issue writes its own scratch platform file in the driver (precedent `p2_forms_web_demo.py`), so P2-RT1.sh needs no edit; pour evidence needs a published `concrete-pour-record` template, a draft submission with a photo file id, and `pre-pour-hold` published (not seeded); the figure is 50 after the assignment confirm and 90 after the pour confirm (S5 Q4)
D42 2026-12-19 Q8 answered by S7: the field is `form_code` (a forms slot `code` is barred by `test_forms_schema.py`); additive schema, no baseline refresh; S7 report
D43 2026-12-19 T5c1 split in two files, `p2_rt1_world.py` (World, Api, helpers) and `p2_rt1_demo.py` (dispatcher, clauses 1 to 4); T5c1 ticket
D44 2026-12-19 T5c2 split in `_b.py` (clauses 5, 6) and `_c.py` (7, 8; hidden runs an in-process app, Q9 a); the pour photo is uploaded on the IWP and cited by id; T5c2 ticket and report
## SEC   F1 MD fixed@2540ce2f6 feed cards of inspections; F2 LO fixed@2540ce2f6 clean text; F3 LO ruled intended (DEFERRED row); F4 MD fixed@2540ce2f6 one live traveler per item. Second review over bc022cf37..head: none found
## OPEN
Q4 gate weight enters the stored IWP figure at the next confirm, not at the verify; owner default stands (accept); needs owner raised S5
Q5 route package adoption by scope; owner default: registry only (DEFERRED row); needs owner raised S3
Q6 traveler completes on the last gate verify without a confirm; owner default: no (D8); needs owner raised S3
Q8, Q9 answered (D42, D44); closed
## NEXT
1. Orchestrator: add the `gate-pg tests/confidentiality` result to `docs/reports/P2-RT1.md` (line is `pending`) and to STATUS if it is not green.
2. Orchestrator: relay 88 with REPORT `docs/reports/P2-RT1.md`; merge to main waits for the tranche release (`just compat-update` there for the `form_code` baseline, DEFERRED row).
3. Owner: Q4, Q5, Q6 (defaults stand); the next increment RT-2a reopens the agent propose tools, offline step recording, the assignment card (DEFERRED rows).
## REFS
Report `docs/reports/P2-RT1.md`; piece and ticket reports `docs/reports/P2-RT1/*.md`; plan `docs/tickets/P2-RT1/README.md`; contract ADR-0040 and `docs/build-spec/specs/route-assignment.md`; DEFERRED rows: `docs/build-spec/DEFERRED.md` section "P2-RT1 follow-ups"; learnings `L-P2-RT1-1` to `-8`; READMEs `packages/tl-modules/route`, `assign`; AGENTS.md row added. Demo `dev/demos/P2-RT1.sh`.
## TRAPS
Pin-list paths: a new module, command, event or SUBJECT_LINKS row moves agent count, shard rows, roles snapshot, webhook scenario, hidden-SQL cap (L-P2-RT1-2). Hidden SQL cap has 347 bytes left; each SUBJECT_LINKS row costs about 900 (DEFERRED).
Long gates run detached (10-minute gate-runner limit); `.gate/` must exist for `tee`; a killed gate leaves summary.txt empty, read summary-live.txt (L-P2-RT1-1).
Demo needs `.venv/bin` on PATH (`tl` bare); a driver run twice in one ledger looks before it makes; the Postgres demo took 1692 s.
`feed_policy: none` needs a `POLICY_EVENT_TYPES` row; `walk.py` marker blocks are reformatted by ruff; punch test flake 00:00 to 01:00 UTC.
