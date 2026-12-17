# P2-RT1 STATE  r=4 base=060ec3895 C=C2b ck=0 gate=n/a wt=/home/user/wt/p2-rt1
r1 plan, five piece specs. r2: S1, S2 merged (C1). r3: S3 merged (C2), S4 and S5 dispatched. r4 (docs only, no suite run): S4 and S5 merged (C2b); T0 split (T0a routes, T0b mirror); T0a, T3, T4 made ready, T0b ready after T0a; T1, T2, T5 staged with real signatures and pins.
## BOARD   (r4: verified against git log at 060ec3895; merges 15daa5571 S4, f88eab727 S5)
S1 p mrg f 381e91a2e route format, package fixture, concrete-pour v1
S2 p mrg f 6fe52d7e0 schema route and assign, workflows, ten words
S3 p mrg f 96e2cd387 handlers, readiness, doer set; 5/5 mutants
S4 p mrg f 15daa5571 read layer, subject rows, walk harness; g 1679 sq, pg 400
S5 p mrg f f88eab727 awp source interface, traveler credit source; 5/5 mutants
T0a t rdy f - five GET read routes in tl_api, shims, gate 8; W3b slot A
T0b t stg f - five WebReadClient methods, mirror rows; ready after T0a merges
T1 t stg f - web traveler page; after T0b
T2 t stg f - web my work today, offer, accept, done, confirm; after T1; Q7
T3 t rdy f - QR card, traveler only (D28); W3b slot B
T4 t rdy f - tl traveler, tl assign reads (D26, D30); W3b slot B
T5 t stg f - seed, demo script, driver; after all; split in 3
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
S4 facts folded into tickets: evidence ids are checked as the lowest viewer who reads the traveler; a privileged traveler (only named accounts) refuses every id, DEFERRED row; `my_work_today(conn, scope, assignee_id, today)` takes `today`, reads no clock; a list or detail is at most 5 statements; `TravelerRow` has `route_package`; steps carry no fact event ids (Q7)
## SEC   (none yet; review at DONE over bc022cf37..<head>, first-parent, rows Sec-2, 3, 4, 6; S4 fix rounds closed F1 HI, F2 MD, round-2 F1, F2 MD)
Re-prove at the review: D20 (hidden traveler answers as unknown id); evidence checks on `RecordStep`; a code on a traveler is hidden through two hops (T3 does not issue one in its tests); agents get 403 on the five reads (T0a).
## OPEN
Q4 a gate step's weight enters the stored IWP figure at the next confirm, not at the inspection verify; owner default: accept; needs owner raised S5
Q5 should a traveler check that the route package is adopted by the scope; owner default: registry only; needs owner raised S3
Q6 should the traveler complete when the last gate is verified without a confirm; owner default: no (D8); needs owner raised S3
Q7 the T2 confirm page needs the seen fact event ids per step line; `StepRow` has none; default: read them from `WebReadClient.history(<traveler id>)`; if that read lacks them, an additive field on `StepRow` (S4 view change); needs orch raised T2 (decided at r5)
## NEXT
1. Orchestrator, W3b: workflow 1 = T0a alone (`p2/rt1-t0a-read-routes`, `/home/user/wt/rt1-t0a`); workflow 2 = T3 and T4 (`p2/rt1-t3-qr-cards`, `/home/user/wt/rt1-t3`; `p2/rt1-t4-cli-reads`, `/home/user/wt/rt1-t4`); `uv sync --all-packages` in each worktree first. Three heavy agents at most. `just check` takes over two minutes: background.
2. Merge T0a, T3, T4 (each ticket one `95` or APPROVALS note: T0a gate 8 five routes). T0a and T4 each add one line to `route/module.py` and `assign/module.py` (`read_routers` after `commands=`, `cli_groups` after `offline_drafts={}`); a conflict there is keep both lines (phrase 131).
3. Dispatch T0b from the merged head (ticket is ready; nothing to paste). Then r5: section 6 check of T1 (RecordStep fields from S3, item 4 split of list and detail page) and T2 (Q7); dispatch T1 then T2; T5 split in three at r6.
4. C3 when T0b, T1 to T5 merge: security review request (Sec-2, 3, 4, 6), full gate, `gate-pg` on touched dirs, `just demo P2-RT1`; DONE round: report <= 80 lines, learnings, README and AGENTS.md row (modules `route`, `assign`).
## REFS
Plan `docs/tickets/P2-RT1/README.md`; specs `S1-route-format.md` to `S5-credit-source.md`; tickets `T0a-read-routes-api.md`, `T0b-web-read-client.md`, `T1-web-traveler.md` to `T5-demo-seed.md`; reports `docs/reports/P2-RT1/S1.md` to `S5.md` (S4 holds the view signatures, S5 the source interface `tl_mod_awp/progress/sources.py`, `route/credit_source.py`).
Contract: `docs/adr/0040-route-step-traveler-assignment.md`, `docs/build-spec/specs/route-assignment.md`. Shared test worlds: `tl_mod_assign/testing.py` (`RtWorld`), `walk_world.py` (`WalkWorld`, `READERS`, `Answer`); walk fixtures to copy: `tests/confidentiality/test_rt1_walk.py` lines 60 to 140. DEFERRED rows: `docs/build-spec/DEFERRED.md` section "P2-RT1 follow-ups" (seven).
Held tests, stubs: none.
## TRAPS
Gate per package with named paths (L-P2-I1-2: a seven-package `just gate` is OOM-killed beside pyright); parity only on touched directories; no `just gen` by the supervisor.
`just check` in the supervisor worktree exits 1 on pyright import errors (packages not synced); builders run `uv sync --all-packages` in their own worktree first. After editing an entry point in a `pyproject.toml` (T3) run `uv sync --all-packages` again: editable metadata is read at install.
Pin-list rule (D15, D16, r4): every ticket's gate names the pins its diff can move, `ls`-checked, and says in the report which moved. T0a: `test_module_hooks_api.py` route set, `test_auth_review.py` `AGENT_MAY_NOT` (+2), twin walk `_FULL["api"]` 1284 to 1289, `test_confidentiality_walk.py` block, `openapi.json` regenerated (baseline never refreshed). T0b: mirror count 63 to 68, `cases()`, `ABSENT`. T4: `OLD_GROUPS` +2. T1, T2: both `PAGE_MODULES` lists, runbook line. T3: none. No ticket runs `just openapi-baseline`.
Traps found at r4: a hook ref outside the module's own package fails module load (D26); any `tl_mod_*` import in `tl_web` fails `test_declared_dependencies`; `tl_web` may import no `sqlalchemy`, no `cur_*`, no `tl_core` beyond `auth` (`test_web_imports`); a route guard nested in a `Reader` is invisible to `WebReadClient._call` (use `_call_view`); a query parameter named `key`, `subject`, `from`, `left` adds twin-walk variants.
Human gates: S1 to S5 approved and merged (APPROVALS lines in place). Next: T0a five GET routes (gate 8) on the `95` line at its merge.
S3 learnings to curate at DONE: module test dirs hold no `__init__.py` beside a conftest; shared test worlds in `tl_mod_*/testing.py`; delegation REASONS has no `signing`; a new command moves `openapi.json` and four tl-api count pins. S4: `feed_policy: none` needs a row in `cards.py` `POLICY_EVENT_TYPES`. S5: a test that clears the progress-source registry must restore it.
