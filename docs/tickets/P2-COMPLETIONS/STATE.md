# P2-COMPLETIONS STATE  r=2 base=75731267d C=C0 ck=0 gate=n/a wt=/home/user/wt/comp-plan
r2 (2026-12-29): plan only; no suite, `just check` not re-run (ck=0 as before). README "Re-plan r1" wins over its rest.
Pieces are `p2/register-comp-*`, merged one by one into `p2/register`; no own integration branch.
## BOARD
S1 p mrg f 75731267d link source, tag subject, evidence author
S2 p mrg f 0d73051b2 module, turnover traveler, walkdown rule
T1 t mrg l 73196124e ITR routes and sheets
S3 p disp f - membership and ITR generation
S4 p todo f - holds, quality read, page tables; after S3
T2 t todo f - demo clauses 1-8; after S4
T3 t todo l - docs, AGENTS row, DEFERRED rows; last
## DEC
D1 2026-12-29 Slice 1 = 4 pieces, 3 tickets; kit and detail sections replace views, surfaces, MCP (README)
D2 2026-12-29 engineering declares `engineering.Tag`: the registry refuses a type the module does not own
D3 2026-12-29 No route attestation in slice 1; hold = ready blocker inside the confirm (README, Q19)
D4 2026-12-29 No package section or phases in slice 1: ITR routes are construction checks; MC waits for Complete (Q20)
D5 2026-12-29 Demo package lives in `dev/seed/demo_project/data/`, not `schema/fixtures`
D6 2026-12-29 Slice 1 needs neither register S7 nor P2-RT2A nor `open_issues`
D7 2026-12-29 Generic link acts refused on `module` links (S1)
D8 2026-12-29 Author rule covers waivers and quality issues; certificate shows members changed since signing
D9 2026-12-29 `applies_to.subtype` of a tag route is the class code (`Pump`); other types lower case
D10 2026-12-29 A waiver is refused when a sheet of any attempt is hidden from the actor; a refusal stays free
D11 2026-12-29 A hand `belongs_to` on the same ends: S3 refuses with its own words, core unchanged (S3 spec)
D12 2026-12-29 ITR classes: Pump, Motor, ManualValve, ControlValve, SafetyValve (verified in standards.yaml); the demo's 4 valves are ManualValve (design 7)
D13 2026-12-29 Caps: 100 tags per assign (design said 500), 30 travelers per generate (write lock)
D14 2026-12-29 S4 counts only a traveler on the class's ITR route (`plan_itrs` `itrs`); `other_route`, `ended`, `ambiguous` must hold
## SEC
none yet. Wave review at W4: S1 doer and links, S3 member reads and by_module door, S4 filtered reads in the blocker.
## OPEN
All default "yes", all for the owner unless said.
Q19 First demo signs without a frozen count of what was covered, added before site use? r1
Q20 First ITR sheets cover construction checks only? r1
Q21 Membership removable only through completions? r1
Q22 A tag whose class has no ITR does not hold the certificate? r1
Q23 Accept the proposed ADR-0090 amendment lines (README)? r1
Q24 quality `traveler_subject.py` `_blockers` reads with no viewer filter; accept or change? r1
Q25 A replaced or deleted member tag: default (S4) it holds as `replaced or deleted` until a person removes it. S1 review
Q26 No ITR in slice 1 for vessels, heat exchangers, compressors, transmitters, lines (so they do not hold)? r2
Q27 The check sheet questions are demo samples; the company writes its real ones? r2
Q28 PERMISSION: ADR-0090 d11 says every completions command is `excluded:reserved`, but a proposal tool needs `eligible` (kit). Default: `eligible` for CreateSystem (S2) and AssignMembers, as plan and demo need; no delegation policy acts today; settle before one can accept. r2
Q29 PERMISSION: GenerateItrs needs `route.traveler.create` besides `completions.system.edit`? (stricter) r2
Q31 A walkdown that answers "no" to the boundary question can still be signed today. Default (S4): it cannot be signed until a new walkdown is recorded. S2 review
Q32 In slice 1 a signed certificate cannot be withdrawn (no void, no reopen; a wrong signature stays). Default: accept for the demo, build the withdrawal before first site use. S2 review
Q30 PERMISSION: a `completions.system.edit` (user) holder links and unlinks any tag with no engineering word, and removing a tag before signing removes its hold (ADR words as designed). r2
## NEXT
1. Orchestrator: finish S2 gate and full review. S2 commits `snapshot_report.html` (root, outside its paths): drop it. Four list tests were uncommitted in its worktree at r2.
2. Merge S2 (regenerate over S1, never hand-merge), then dispatch T1, then S3 after T1.
3. S3 spec relies on S2: `CreateSystem`, `cur_completions_system(id, scope, kind, parent_id)`, `names.py`, `handlers/create.py` `_require_system`, `testing.py`, the package file and its path. Re-check these if S2 review changes them.
4. After S3: S4 spec (uses `members`, `plan_itrs`). Then T2, T3, security review, full gate, demo.
5. Demo clause 8 needs MCP proposal tools: S2 and S3 add only the rows. Spec it before T2.
## REFS
Plan `README.md`; specs `S1-core-seams.md`, `S2-module-spine.md`, `S3-membership-and-itrs.md`; ticket `T1-itr-routes.md`.
Provided (T1): `provided/{itr-forms.yaml,itr-routes.yaml,test_itr_routes.py.txt}`. No stubs for S3.
Design `docs/build-spec/module-designs/completions.md`; ADR `docs/adr/0090-completions-on-routes.md`.
Precedents: techreg `handlers/travelers.py`; quality `handlers/issue.py`.
Not verified: that route CLI and web traveler pages show a Tag or System subject; the provided T1 test was not run under pytest (lint needs S2's access words).
## TRAPS
`uv run` in a new worktree builds a venv first. `uv sync --all-packages` after the new package.
`just gate PATHS` is one process: set TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" for large package sets.
