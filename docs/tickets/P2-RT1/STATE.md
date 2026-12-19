# P2-RT1 STATE  r=5 base=747914941 C=C2b ck=0 gate=n/a wt=/home/user/wt/p2-rt1
r1 plan, five piece specs. r2: S1, S2 merged (C1). r3: S3 merged (C2), S4 and S5 dispatched. r4 (docs only): S4, S5 merged (C2b); T0 split; T0a, T3, T4 ready. r5 (docs only, no suite run): T0a, T3, T4 merged; T0b running; web tickets re-cut into T1a, T1b, T2a, T2b, T2c (ready after T0b); T5 split in T5a, T5b, T5c (staged); security brief in README; Q7 settled (D34).
## BOARD   (r5: verified against git log at 747914941; merges 953b58d21 T4, 1a41b6bf5 T3, 5dfd8a03b T0a, 747914941 APPROVALS)
S1 p mrg f 381e91a2e route format, package fixture, concrete-pour v1
S2 p mrg f 6fe52d7e0 schema route and assign, workflows, ten words
S3 p mrg f 96e2cd387 handlers, readiness, doer set; 5/5 mutants
S4 p mrg f 15daa5571 read layer, subject rows, walk harness; g 1679 sq, pg 400
S5 p mrg f f88eab727 awp source interface, traveler credit source; 5/5 mutants
T0a t mrg f 5dfd8a03b five GET read routes; gate 748 passed; no findings
T0b t disp f - five WebReadClient methods, mirror rows; workflow running, merges soon
T1a t rdy f - web traveler list and detail pages; after T0b; W4 workflow 1
T1b t rdy f - web record-step POST; after T0b; W4 workflow 1
T2a t rdy f - web my-work and assignment pages; after T0b; W4 workflow 1
T2b t rdy f - web accept, done, offer; after T0b; W4 workflow 2
T2c t rdy f - web confirm page and POST (Q7 settled); after T0b; W4 workflow 2
T3 t mrg f 1a41b6bf5 scan card of a traveler (D28); 28 tests
T4 t mrg f 953b58d21 tl traveler, tl assign reads (D26, D30)
T5a t stg f - seed section route; after web batch (or beside it)
T5b t stg l - dev/demos/P2-RT1.sh and its text test; after T5a
T5c t stg f - driver p2_rt1_demo.py, 8 clauses; last; may split at its check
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
## SEC   (none yet; review at DONE over bc022cf37..<head>, first-parent, rows Sec-2, 3, 4, 6; brief in README; S4 fix rounds closed F1 HI, F2 MD, round-2 F1, F2 MD)
Re-prove at the review: D20 (hidden traveler answers as unknown id); evidence checks on `RecordStep`; a code on a traveler is hidden through two hops (T3 does not issue one in its tests); agents get 403 on the five reads (T0a).
## OPEN
Q4 a gate step's weight enters the stored IWP figure at the next confirm, not at the inspection verify; owner default: accept; needs owner raised S5
Q5 should a traveler check that the route package is adopted by the scope; owner default: registry only; needs owner raised S3
Q6 should the traveler complete when the last gate is verified without a confirm; owner default: no (D8); needs owner raised S3
Q7 closed r5 (D34): fact event ids from `WebReadClient.history`; no owner question
## NEXT
1. Orchestrator: T0b merges (workflow running). Then W4 workflow 1 = T1a, T1b, T2a (`p2/rt1-t1a-web-traveler-pages`, `p2/rt1-t1b-web-record-step`, `p2/rt1-t2a-web-my-work`; worktrees `/home/user/wt/rt1-t1a`, `rt1-t1b`, `rt1-t2a`), `uv sync --all-packages` in each first. Disjoint files; the only shared file is `tests/walk.py`, each ticket in its own marked block (a merge conflict there is keep both lines, phrase 131). `just check` takes over two minutes: background.
2. W4 workflow 2 = T2b, T2c (`p2/rt1-t2b-web-offer-accept-done`, `p2/rt1-t2c-web-confirm`) when a slot is free (three heavy agents at most: supervisor rounds count); T5a may take the free slot. Merge each; gate 8 lines on the `95` line (T1a, T2a: two GET routes each; T1b: one POST; T2b: one GET, three POST; T2c: one GET, one POST) and one APPROVALS line each.
3. After the web batches merge: T5b, then T5c from the merged head (the dispatching round re-runs the section 6 check on T5c: split in two modules if the driver passes about 400 lines; staged tickets need pasted interfaces from the web reports).
4. C3 when all merge: security review request over `bc022cf37..<head>` per the README brief (stronger tier, one reviewer), full gate, `gate-pg` on touched dirs, `just demo P2-RT1` (both backends); DONE round: report <= 80 lines, learnings, README and AGENTS.md row (modules `route`, `assign`, web pages, demo).
## REFS
Plan `docs/tickets/P2-RT1/README.md`; specs `S1-route-format.md` to `S5-credit-source.md`; tickets `T0a-read-routes-api.md`, `T0b-web-read-client.md`, `T1a-web-traveler-pages.md`, `T1b-web-record-step.md`, `T2a-web-my-work.md`, `T2b-web-offer-accept-done.md`, `T2c-web-confirm.md`, `T3-qr-cards.md`, `T4-cli-reads.md`, `T5a-demo-seed.md`, `T5b-demo-script.md`, `T5c-demo-driver.md`; reports `docs/reports/P2-RT1/S1.md` to `S5.md`, `T0a.md`, `T3.md`, `T4.md` (S4 holds the view signatures, S5 the source interface `tl_mod_awp/progress/sources.py`, `route/credit_source.py`).
Contract: `docs/adr/0040-route-step-traveler-assignment.md`, `docs/build-spec/specs/route-assignment.md`. Shared test worlds: `tl_mod_assign/testing.py` (`RtWorld`), `walk_world.py` (`WalkWorld`, `READERS`, `Answer`); walk fixtures to copy: `tests/confidentiality/test_rt1_walk.py` lines 60 to 140. DEFERRED rows: `docs/build-spec/DEFERRED.md` section "P2-RT1 follow-ups" (seven).
Held tests, stubs: none.
## TRAPS
Gate per package with named paths (L-P2-I1-2: a seven-package `just gate` is OOM-killed beside pyright); parity only on touched directories; no `just gen` by the supervisor.
`just check` in the supervisor worktree exits 1 on pyright import errors (packages not synced); builders run `uv sync --all-packages` in their own worktree first. After editing an entry point in a `pyproject.toml` (T3) run `uv sync --all-packages` again: editable metadata is read at install.
Pin-list rule (D15, D16, r4): every ticket's gate names the pins its diff can move, `ls`-checked, and says in the report which moved. T0a: `test_module_hooks_api.py` route set, `test_auth_review.py` `AGENT_MAY_NOT` (+2), twin walk `_FULL["api"]` 1284 to 1289, `test_confidentiality_walk.py` block, `openapi.json` regenerated (baseline never refreshed). T0b: mirror count 63 to 68, `cases()`, `ABSENT`. T4: `OLD_GROUPS` +2. T1a to T2c: both `PAGE_MODULES` lists and the runbook line are done by the supervisor (r5, D33); each adds its own `walk.py` entries. T3: none. No ticket runs `just openapi-baseline`.
Traps found at r4: a hook ref outside the module's own package fails module load (D26); any `tl_mod_*` import in `tl_web` fails `test_declared_dependencies`; `tl_web` may import no `sqlalchemy`, no `cur_*`, no `tl_core` beyond `auth` (`test_web_imports`); a route guard nested in a `Reader` is invisible to `WebReadClient._call` (use `_call_view`); a query parameter named `key`, `subject`, `from`, `left` adds twin-walk variants.
Human gates: S1 to S5, T0a approved and merged (APPROVALS lines in place; the owner delegated ticket merges into p2/rt1 to the orchestrator, no owner question per ticket). Next: gate 8 lines for the web routes (T1a to T2c), one APPROVALS line each.
S3 learnings to curate at DONE: module test dirs hold no `__init__.py` beside a conftest; shared test worlds in `tl_mod_*/testing.py`; delegation REASONS has no `signing`; a new command moves `openapi.json` and four tl-api count pins. S4: `feed_policy: none` needs a row in `cards.py` `POLICY_EVENT_TYPES`. S5: a test that clears the progress-source registry must restore it.
Traps found at r5: a web route with a path parameter needs a `NO_RECORD_TEXT` or `WALK` entry in `packages/tl-web/tests/walk.py` (`test_web_auth.py::test_every_parameter_route_is_walked_or_named`), and an entry for a route that is gone fails the twin test; a new page module must exist before its name is in `PAGE_MODULES` (`test_web_imports.py` imports each); `test_web_csrf.py` finds every POST by itself (call `csrf.verify`); a refusal reaches a page as `! <text>` through `WebRoute` only if the page does not catch it; tests in `tl_web` build their own `WalkWorld` + `Harness` (no shared fixture: importlib mode); route docstrings are OpenAPI descriptions, keep them one line (T0a learning).
T0a learnings to curate at DONE: `docs/reference/openapi.json` takes each route docstring as its description (one line only); `just gate <15 paths>` ran 22 minutes as one part.
