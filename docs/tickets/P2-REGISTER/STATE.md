# P2-REGISTER STATE  r=1 base=03ade32e8 C=C0 ck=0 gate=n/a wt=/home/user/wt/register
r1 (2026-12-21): plan check already answered in README (GO AFTER FIXES, F1 to F17 answered); no new PLANCHK. Plan verified against code at p2/register head (= p2/field 3d3eeb325 + one branch-list commit). Trunk p2/field; default branch lacks the held tranche; no merge there.
Unit map (README name = piece id): U1a=S1, U1b=S2, U3a=S3, U3b=S4, U5=S5, U2=S6, U4=S7, U6=S8. Tickets keep their README names; ticket ids T01.. are numbered as cut.
## BOARD   (all staged by r1, none dispatched yet)
S1 p mrg f cc1ab049a U1a spine: schema techreg, 8 words, item source, FW numbering, CreateItem, depth lint, R17 text; step zero first
T01 t mrg l - T-fix part a: 3 weld forms + weld-visual checklist; provided test committed
S2 p todo f - U1b loader, views, walk world, LABEL test (spec r2, after S1 merge and Q3)
S3 p blk f - U3a traveler class (needs P2-QUAL U0, Q1)
S4 p blk f - U3b travelers, roll-up, ITP, reconfig-due (needs S2, S3, U0)
S5 p todo f - U5 SetItemClass, five-reader walks (after S2)
S6 p todo f - U2 import, revise, supersede, void (after S2)
S7 p todo f - U4 register credit source, both-paths refusals (after S4)
S8 p blk f - U6 sampling; waits RT-2a reconfigure, else REG-2
T02 t todo l - T-fix part b: pack yaml, import maps, sample CSV/XLSX (after S2 freezes item_types, S6 freezes import_maps)
T03 t todo f - T-cli: tl techreg ls/show/import, tl report techreg (after S2, S6)
T04 t todo f - T-gen: generator section, seed ORDER (after S2)
T05 t todo f - T-api1; T06 T-api2 (GET routes, walk rows, AGENT_MAY_NOT; after S2)
T07 t todo f - T-webc; T08 T-web1; T09 T-web2; T10 T-qr (after T06)
T11 t todo f - T-drv1; T12 T-drv2 (after all pieces); T13 T-done docs (lite)
## DEC
D1 2026-12-21 Owner defaults answer R1 to R19; ADR-0043, ADR-0044 (and 0041, 0050, 0051) accepted (commit 6237157ca). Confidentiality test RUNS deferred, designs and walk rows stay. Holds: no compat-update, no event-schemas or openapi baseline refresh, no merge to default, no real SMS/chat.
D2 2026-12-21 HSQL-S1 merged (9e610e3d4): headroom 1,579 bytes, next SUBJECT_LINKS row costs 809 then 831; a "second row needs 1,640". The two register source parts (item, traveler) are unmeasured: S1 step zero measures with a stop rule (over cap: return blk, owner decides ADR-0041 option C). README has no recorded cap-test figure; this is the figure (docs/reports/P2-PROCESS-V3/HSQL-S1.md).
D3 2026-12-21 Round 1 batch is S1 and T01 only (two register slots). S3 and S4 cannot start: P2-QUAL U0 is not built (Q1). S2 waits for S1 merge (needs its tables and rules seam).
D4 2026-12-21 T-fix split: T01 now (forms and checklist have formats in tree); T02 later (pack yaml needs the techreg section shape from S2, import maps and CSV/XLSX need the import freeze from S6). The README's "T-fix first in merge order" holds for T01 only.
D5 2026-12-21 Seam: S1 `CreateItem` reads item types through a `PackRules` protocol (`rules.py`, `StaticRules`, `testing.use_rules`) so it needs no pack loader; S2 replaces it with the adopted package's `techreg.item_types`. Why: loader (U1b) comes after the command (U1a) in the plan.
D6 2026-12-21 Seam with P2-SITEFORMS (branch p2/siteforms, not on this base): (a) `ModuleSpec.package_loaders` (modules.py:361) and `PackageLoader` exist only there; S2's `techreg` section loader and publish checks use that hook, so S2 needs p2/siteforms on its base (Q3). (b) `PackageDoc` sections are in tl_schema/packages.py (permits.kinds pattern with alias); S2 adds `techreg.item_types` the same way and conflicts textually with siteforms there, lint.py and schemareg analysis.py. (c) LOOKUP_TYPES (tl_core/forms/types.py, ADR-0080 d1: extending is an ADR) lacks `techreg.Item`; D6 of siteforms deferred it here: a REG ticket after S2 adds it, with an ADR-0080 amendment line and the forms depth rule (forms/subject_depth.py refuses a form subject whose own subject has a subject; a submission about a traveler is fine, about an assignment refused). (d) shared files S1 also edits: access-words.yaml (siteforms count 120), numbering/patterns.yaml, pins: S1 asserts on names, merges by the orchestrator regenerate.
D7 2026-12-21 R17 (neutral `key not available` for every create in every module) is step 6 of S1, its own commit, so the orchestrator can split it if it moves more than ~10 outside tests.
D8 2026-12-21 Slice 1 closed to agents as designed (every command excluded:reserved, every read AGENT_MAY_NOT); REG-2 carries R6 reads, propose tools, derived door, clause 7 if RT-2a is late.
D9 2026-12-22 S2 onward waits for the module kit (ADR-0046, branch p2/kit): S2 is planned again on `kit.yaml` once the kit and P2-SITEFORMS are merged here.
## SEC
(none yet; reviews planned after S5 merges and at DONE, README Security rows SR1 to SR6)
## OPEN
Q1 P2-QUAL U0 (Route subject registry, applies_to.subtype, WaiveStep/AddStep/VoidTraveler: ADR-0051 d1, d2, d8) is NOT built: docs/tickets/P2-QUAL holds only a README, no p2/qual branch exists (the name is only in dev/integration-branches.txt). S3 and S4 wait. Options: (a) wait for P2-QUAL; (b) pull U0 into p2/register as builder piece S0 (spec from ADR-0051 and QUAL README row U0; route files, owner gate on the route interface). Supervisor recommends (b) if QUAL has not started by the time S2 merges; the register consumes d1 and d2 only (d8 stays QUAL's). needs orch/owner raised r1
Q2 Headroom contention: 1,579 bytes serves register item + traveler parts, P2-QUAL U1a (one SUBJECT_LINKS row, 809) and siteforms (must not move it). S1 step zero measures first; QUAL U1a must not merge before S1's report is read. needs orch raised r1
Q3 Does p2/siteforms reach p2/field (or get merged into p2/register by the orchestrator) before S2? Its owner gates (compat-update, owner pins) are pending, so it may not land soon. If not: S2 waits, or the orchestrator merges the p2/siteforms head into p2/register after S1 (conflict files in D6). needs orch raised r1
Q4 RT-2a (reconfigure, add-step, on_reject) is not built: clause 7 and S8 move to REG-2 per README unless RT-2a lands first. Confirm. needs orch raised r1
## NEXT
1. Orchestrator: dispatch S1 (builder, worktree /home/user/wt/register-s1, branch p2/register-s1-spine) and T01 (workflow, branch p2/register-t01-weld-forms). Disjoint paths; both outcome lines back to r2.
2. Orchestrator: answer Q1 to Q4 in the r2 message.
3. r2 after S1 merges (C1): write S2 spec (loader, views, walk world with a restricted item, LABEL walk test, section freeze item_types, A-REG-6) and the T03/T04/T05 tickets whose interfaces then exist; clause 9 CLI leg first.
4. r3: S5 and S6 specs (W3) once S2 merged; T02 after S2 and S6 freezes; first security review after S5 merges.
5. S3, S4 (traveler class, travelers) on Q1; S7 after S4; S8 only if RT-2a lands.
6. Read-only: no supervisor-built code so far; r1 own diff is one 45-line provided test.
## REFS
Plan README docs/tickets/P2-REGISTER/README.md; design docs/build-spec/module-designs/technical-register.md (sections 2.5, 3.3, 5 pins, 4 clauses); ADR-0043/0044/0041/0051; specs S1-spine.md, T01-weld-forms.md; provided test packages/tl-core/tests/test_techreg_fixture_forms.py (committed). Precedent: docs/tickets/P2-RT1/S2, S4 and reports; tests/confidentiality/test_rt1_walk.py, test_qr_rows.py. siteforms: git show p2/siteforms:<path> (modules.py package_loaders, forms/types.py LOOKUP_TYPES, permits kinds_loader.py, forms/subject_depth.py). Learnings: L-P2-FIELD-5 (fence allow-lists listed file by file, no-stale-entry check), L-P2-FIELD-6 (allow-list edit needs reason, existence check, test; widening a fence = OPEN, not retry), L-P2-SITEFORMS-1 (gate packages/tl-cli/tests and tests/tools when a shared roster or fixture moves; whole suite at each checkpoint), L-P2-MOD2-1/-2/-5/-12/-13, L-P2-MOD3-1/-3/-4 (README list).
## TRAPS
Gates take ~45 min over tests/tools or demo seeds; name explicit files; first merge after a change stales ok-keys. `just check` red only at tl_schema.compat --check until owner runs compat-update (held): every spec says so. check-pins.sh reads added `len(...) == NN` lines: assert on names. A new module event needs a tl:valid_time slot; valid_time_baseline.toml never grows. `uv sync --all-packages` after a new package or entry point. Wide `just gen` rewrites gen_pin_manifest: run before `just check`. Worktree /home/user/wt/register is the supervisor's; builders use their own named worktrees. Hidden-SQL headroom is 1 row: any unplanned SUBJECT_LINKS or source part spends it.
