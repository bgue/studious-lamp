# P2-COMPLETIONS STATE  r=3 base=7ad10cb9b C=C0 ck=0 gate=n/a wt=/home/user/wt/comp-plan
r3 (2026-12-30): plan only; no suite and no `just check` run (ck=0 as before). README "Re-plan r1" wins over its rest.
This branch was cut at e30c816ee; the S3 fixes 7ad10cb9b were read, not merged.
Pieces are `p2/register-comp-*`, merged one by one into `p2/register`; no own integration branch.
## BOARD
S1 p mrg f 75731267d link source, tag subject, evidence author
S2 p mrg f 0d73051b2 module, turnover traveler, walkdown rule
T1 t mrg l 73196124e ITR routes and sheets
S3 p mrg f 7ad10cb9b membership and ITRs
S4a p disp f - holds and open category A; after S3
S4b p stg f - tables, offers, evidence list; after S4a
S5 p disp f - two agent proposal tools; after S3
T2 t mrg f 0ee9d4680 demo clauses 1-4
T4 t todo f - demo clauses 5-8; after S4b, S5, T2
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
D15 2026-12-30 S4 split: S4a holds the signature, S4b shows it; about 260 and 170 lines (S4a, S4b)
D16 2026-12-30 Holds read at the LOWEST viewer for everybody, through the class filter; a dropped record holds by one flag (S4a)
D17 2026-12-30 Held keys: every step with a sign word, not the literal `mc`; an unreadable package holds (S4a)
D18 2026-12-30 The page's "Before" table prints the hold's own function; counts `n/a` when something cannot be checked (ADR-0090 d9)
D19 2026-12-30 Kit offers: `state in (command.states or ("",))`; today only the three completions acts change (table in S4b)
D20 2026-12-30 The three acts are not offered on a `system`, only on a subsystem (S4b)
D21 2026-12-30 "Changed since signing" compares ledger order, never clocks (S4b)
D22 2026-12-30 Web evidence list on a turnover traveler shows only its own sheets: cheap, built in S4b
D23 2026-12-30 The proposal tools are a piece (S5): the allow line is authorization, over 5 files
D24 2026-12-30 The demo agent proposes `200-03`: clause 2 already makes `200-02`
D25 2026-12-30 Newest fact of the current attempt is the walkdown that counts; a sheet changed after recording holds (S4a)
## SEC
F1 LO open A `propose_members` proposal stores tag numbers as text; the proposal reader filter works on record ids. Not reachable
while no tag has a class (S3 review). Wave review; settle before a tag can be restricted.
Wave review at W4: S1 doer and links; S3 member reads and by_module door; S4a filtered reads in the blocker; S4b record text on
the page; S5 agent surface. Quality's own `_blockers` with no viewer: Q24.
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
"n/a" on that question signs, as only "no" fails it. S4a review
Q32 In slice 1 a signed certificate cannot be withdrawn (no void, no reopen; a wrong signature stays). Default: accept for the demo, build the withdrawal before first site use. S2 review
Q33 PERMISSION: something the lowest reader may not read holds the signature. The page then says "Every tag and item can be
checked: blocked" and `n/a` for all counts, so a reader learns that something hidden exists, not what. Default: yes, hold and
say this. Cost: such a subsystem can be signed by nobody, a controller included. Not reachable today. r3
Q34 PERMISSION: the subsystem page shows tag numbers, ITR step counts, keys of open category A items and the signer's name to
everyone with `completions.view`, also without the quality, route or engineering read word. Default: yes, no titles or texts
(the technical register does the same). r3
Q35 An ITR verified although its check sheet has a "no" answer counts as complete. Default: yes, the verifier decides and can
refuse it; only the walkdown is held (Q31). r3
Q36 A tag with no class holds the certificate until it is classed. Default: yes; Q22 covers a class without an ITR only. S3 review
Q37 Open category A items count when raised from the subsystem or a tag in it. An item that only has the system name typed in its
"system" field does not count, and items on a replaced tag's old number stop counting once that tag is removed. Default: yes,
and the runbook says so. r3
Q38 A finished member holds for good once its class changes, its class's ITR route leaves the packages in force, or a second
package adds one: its traveler is complete and takes no void. The only way out is to remove the tag, which drops its open
items from the check. Default: yes for the demo, and the runbook says so; a way to redo the ITRs before first site use. S4a review
Q30 PERMISSION: a `completions.system.edit` (user) holder links and unlinks any tag with no engineering word, and removing a tag before signing removes its hold (ADR words as designed). r2
## NEXT
1. Orchestrator: finish the S3 re-check, merge S3 into `p2/register`, merge this plan branch.
2. Dispatch S4a, S5 and T2 together (3 slots; their paths meet only in `uv.lock` and the completions docs: second one re-locks).
3. S4b after S4a. If the S4a review changes `checks_of` or `Check`, re-read S4b section 2 first.
4. Then a round for T4 (clauses 5 to 8) and T3, on the answers to Q31 and Q33 to Q37 or their defaults.
5. T3: a runbook line for Q38. It must hold these DEFERRED rows: route's "linked record" words mislead for any other hold (README, found 2); batch 1b
   (attestation, report); F1; the evidence list, if S4b leaves it out.
6. W4: security review, full gate, demo on both databases.
## REFS
Plan `README.md`; specs `S1`, `S2`, `S3`, `S4a-certificate-holds.md`, `S4b-page-and-offers.md`, `S5-proposal-tools.md`;
tickets `T1-itr-routes.md`, `T2-demo-clauses-1-4.md`.
Provided (T1): `provided/{itr-forms.yaml,itr-routes.yaml,test_itr_routes.py.txt}`. No stubs or provided tests for r3.
Design `docs/build-spec/module-designs/completions.md`; ADR `docs/adr/0090-completions-on-routes.md`.
Precedents: techreg `handlers/travelers.py`; quality `handlers/issue.py`.
Seeded once at planning (`core,engineering`): tag classes, numbers and the 9 s in T2. T2's commands were not run.
## TRAPS
`uv run` in a new worktree builds a venv first. `uv sync --all-packages` after the new package.
`just gate PATHS` is one process: set TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" for large package sets.
