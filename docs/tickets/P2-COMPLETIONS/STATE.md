# P2-COMPLETIONS STATE  r=4 base=8722c84ce C=C2 ck=0 gate=n/a wt=/home/user/wt/comp-plan
r4 (2026-12-30): plan only; no suite and no `just check` run. README "Re-plan r1" wins over its rest.
This branch is at `p2/register` 8722c84ce (S1, S2, S3, S4a, S5, T1, T2 merged) plus this plan commit.
Pieces are `p2/register-comp-*`, merged one by one into `p2/register`; no own integration branch.
## BOARD
S1 p mrg f 75731267d link source, tag subject, evidence author
S2 p mrg f 0d73051b2 module, turnover traveler, walkdown rule
T1 t mrg l 73196124e ITR routes and sheets
S3 p mrg f 8252ac536 membership and ITRs
S4a p mrg f 8722c84ce holds and open category A
S4b p mrg f 5c10e391b page, offers, evidence list
S5 p mrg f 2fd19592c two agent proposal tools
T2 t mrg f fcd5e81e7 demo clauses 1-4
T4 t mrg f 8a30e0a06 demo clauses 5-8
T3 t mrg l 5b69869c6 docs from provided texts
W4 - done f a9dfb2ebb wave security review: 4 MD, 4 LO
S6 p disp f - W4 F1 F2 F4 F5 F7 F8
S7 p mrg f efa49842d W4 F3 category A
W4 - stg f - security review brief written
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
D26 2026-12-30 T4: `hsato` gets `completions` superuser and signs; `pnair` records the walkdown (T4)
D27 2026-12-30 "Failed ITR" = a sheet with "no", refused by the verifier, all other ITRs done: ITRs read 11 of 12 (T4)
D28 2026-12-30 T4 closes a real deficiency through `co.acme.quality-routes@1.2.0`, not by voiding it (T4)
D29 2026-12-30 T3 copies two provided texts; `AGENTS.md` row is only quoted in its report (G5) (T3)
D30 2026-12-30 T4 stop 1150 lines for both demo files (593 now)
## SEC
F1 LO open A `propose_members` proposal stores tag numbers as text; the proposal reader filter works on record ids. Not reachable
while no tag has a class. In W4 brief item 1 and DEFERRED (T3); settle before a tag can be restricted.
W4: `W4-security-review.md`, range c5587acaf..head after T4. Quality's own `_blockers` with no viewer: Q24.
## OPEN
**Answered 2026-12-30: the owner accepts the default of Q19 to Q41** (`OWNER-QUESTIONS.md`). Kept here as the record.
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
Q39 PERMISSION: whoever waived a member's ITR may also sign. Default: yes, a walkdown by another person is always there (S6). W4 F2
Q40 PERMISSION: category A is left only with `quality.punch.verify` / `quality.issue.void`. Default: yes, built in S7. W4 F3
Q41 An ITR sheet voided or returned after the confirm: the ITR still counts. Default: yes for the demo, a hold together with Q38. W4 F4
## NEXT
1. S6 and S7 (wave review fixes), each reviewed; then the owner questions of W4, the runbook lines, the increment report.
2. Slice 2: the RFC step needs a check sheet or a change of the walkdown check (DEFERRED).
3. Owner: gates G1, G2, G3, G5 pending (G5: the `AGENTS.md` row quoted in T3's report). G4 and all questions are answered.
## REFS
Plan `README.md`; specs `S1`, `S2`, `S3`, `S4a-certificate-holds.md`, `S4b-page-and-offers.md`, `S5-proposal-tools.md`;
tickets `T1-itr-routes.md`, `T2-demo-clauses-1-4.md`, `T3-docs.md`, `T4-demo-clauses-5-8.md`.
Provided (T1): `provided/{itr-forms.yaml,itr-routes.yaml,test_itr_routes.py.txt}`. Provided (T3):
`provided/completions-{runbook,reference}.md`. Brief `W4-security-review.md`; owner list `OWNER-QUESTIONS.md`.
Design `docs/build-spec/module-designs/completions.md`; ADR `docs/adr/0090-completions-on-routes.md`.
## TRAPS
`uv run` in a new worktree builds a venv first. `uv sync --all-packages` after the new package.
`just gate PATHS` is one process: set TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" for large package sets.
