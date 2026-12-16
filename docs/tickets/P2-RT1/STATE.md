# P2-RT1 STATE  r=3 base=bc022cf37 C=C2 ck=0 gate=n/a wt=/home/user/wt/p2-rt1
r1 wrote the plan, five piece specs, five staged tickets. r2: S1, S2 merged (C1), S3 dispatched. r3 (docs only, no suite run): S3 merged (C2, `96e2cd387`); S4 and S5 made ready and dispatched together (W3, no shared file); T0 added (D22); T1 to T5 stay staged.
## BOARD   (r3: verified against git log at d48d221c0; merges 6fe52d7e0 S2, 381e91a2e S1, 96e2cd387 S3)
S1 p mrg f 381e91a2e route format, package fixture, concrete-pour v1; ck0 g0 pg0
S2 p mrg f 6fe52d7e0 schema route and assign, workflows, ten words; ck0 g0
S3 p mrg f 96e2cd387 handlers, readiness, doer set; g0 pg0 1256/225; 5/5 mutants
S4 p disp f - read layer, subject rows, walks, harness; W3 slot A, r3
S5 p disp f - awp source interface, traveler source; W3 slot B, r3
T0 t stg f - five GET read routes, client mirror (D22); after S4 S5
T1 t stg f - web traveler page; after S4 T0
T2 t stg f - web my work today, offer, accept, done, confirm; after T1 T0
T3 t stg f - QR cards for traveler and assignment; after S4
T4 t stg l - tl traveler, tl assign reads; after S4
T5 t stg f - seed, demo script, driver; after all; expect split in 3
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
## SEC   (none yet; review at DONE over bc022cf37..<head>, first-parent, rows Sec-2, 3, 4, 6; Sec-1, Sec-5 out)
## OPEN
Q1 closed r3 (D22): T0 before T1
Q2 closed r3: S3 merged without a split
Q3 closed r2 (D17)
Q4 a gate step's weight enters the stored IWP figure at the next confirm, not at the inspection verify (quality triggers no recompute); owner default: accept; needs owner raised S5
Q5 should a traveler check that the route package is adopted by the scope; owner default: registry only (DEFERRED row); needs owner raised S3
Q6 should the traveler complete when the last gate is verified without a confirm; owner default: no, completion only on a confirm (D8); needs owner raised S3
## NEXT
1. Orchestrator: dispatch S4 (`p2/rt1-s4-read-layer`, `/home/user/wt/rt1-s4`) and S5 (`p2/rt1-s5-credit-source`, `/home/user/wt/rt1-s5`) from the r3 st@ commit, both builders (W3, two slots). Human gates at merge: S4 (`confidentiality.py` rows, walks), S5 (awp source interface). Run `uv sync --all-packages` in each worktree first (TRAPS).
2. r4 (after S4 and S5 merge, C2b): paste the S4 view signatures and S5 interface into T0, T1 to T4; section 6 check of T0; dispatch T0 alone (W3 slot that frees), T3 and T4 in one workflow beside it (T3, T4 read the views directly).
3. r5: T1, T2 after T0 (one workflow); T5 split in 3 (seed, script, driver) after everything; security review request at C3 (Sec-2, 3, 4, 6; D20 is one of the findings to re-prove).
4. DONE round: report <= 80 lines, learnings, README and AGENTS.md row (modules `route`, `assign`), demo `dev/demos/P2-RT1.sh`.
## REFS
Plan `docs/tickets/P2-RT1/README.md`; specs `S1-route-format.md` to `S5-credit-source.md`; staged tickets `T1-web-traveler.md` to `T5-demo-seed.md` (all in `docs/tickets/P2-RT1/`).
Contract: `docs/adr/0040-route-step-traveler-assignment.md`, `docs/build-spec/specs/route-assignment.md` sections 1 to 6. Models: `docs/tickets/P2-PUNCH/S1-schema-and-module.md` (new record type), `docs/tickets/P2-MOD3/S2-snapshot.md` (piece anatomy).
Learnings to fetch by id: L-P1-I1-8, L-P1-I7A-15, L-P1-I7A-17, L-P1-I6-6, L-P1-SEC1-1, L-P1-UX-1, L-P2-I1-1, L-P2-I1-2.
Held tests, stubs: none; S3 report `docs/reports/P2-RT1/S3.md`; shared test world `packages/tl-modules/assign/src/tl_mod_assign/testing.py` (`RtWorld`).
## TRAPS
Gate per package with named paths (L-P2-I1-2: a seven-package `just gate` is OOM-killed beside pyright); Postgres parity only on touched directories; no `just gen` by the supervisor (S1 and S2 run it); pinned-list failures from new fixtures and words are expected, rule 12.
`just check` in this worktree exits 1 on 5795 pyright import errors (workspace packages not synced here; the commit is docs only): run `uv sync --all-packages` or the session hook in each builder worktree before its gate.
Human gates: S1 and S2 approved and merged (APPROVALS lines in place); S3 on the 95 line.
Gate paths: `ls` every path in a gate line before dispatch (S1 died with pytest exit 4 on a missing dir). Name every test that enumerates what the diff touches (pinned module lists, template and fixture globs): `tests/services/test_module_hooks.py`, `test_modules_offline.py`, `packages/tl-modules/forms/tests/test_template_commands.py`; the builder runs them in its gate and names them in the report.
S1 and S2 reviews found only gate gaps; `just check` takes over two minutes (run it in the background).
S3 learnings to curate at DONE: module test dirs hold no `__init__.py` beside a conftest; shared test worlds in `tl_mod_*/testing.py`; delegation REASONS has no `signing`; a new command moves `openapi.json` and four tl-api count pins.
A process-wide progress-source registry (S5) must be restored by any test that clears it.
