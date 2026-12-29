# P2-QUAL STATE  r=9 base=7a9682365 C=C0 ck=- gate=n/a wt=/home/user/wt/qual-plan

## BOARD
U0a p mrg f 4bab63531 route subjects, `applies_to.subtype`
U0b p mrg f 1c33734d8 route acts
t1 t mrg f 268bd34db record_id only
U2a p mrg f d037d5c25 hop rules
U2c p mrg f d037d5c25 depth rule, all writers
U1a p mrg f 57ecef052 issue record, two commands
Q1 p mrg f 7b23107a8 signed steps, ready blocker
Q2 p mrg f 942650e62 issue register on every surface
t2 t mrg l 417845e8c quality routes package
G1 p mrg f 9a7131bba gate follows the newest reinspection
G2 p mrg f c1066ccc2 verified gate completes and credits
G3 p mrg f e7038d9a1 checklist code
Q3a p mrg f d4fb2d00d void, CAR hold, propose_issue
K6 p mrg f d96ca4737 an offer carries what is shown; reviewed with Q3b
Q3b p mrg f a602bcbe8 step acts and offers
SR1 p mrg f c95432dc7 wave review F1 to F9, two rounds
Q4 p mrg f 937790000 demo, both databases; seed adopts the routes; rerun on the merge, 9 of 9 on both
U4a p mrg f 2f2d256d7 instrument register, three review rounds
U4b p mrg f 7c459e183 calibration block, impact read, calibration issue; no U4c
t7 t mrg f 005b56f1b routes qsr and deficiency, package 1.2.0
SR2a p disp f - DONE review F2, F3: a check never outlives its work
SR2b p disp f - DONE review F1, F4: editions follow, partial rebuild

## DEC
D1 2026-12-24 p2/qual cut from p2/register; README "Re-plan r1".
D2 2026-12-24 Waived step: no credit, stays in denominator; inspection steps not waivable or added.
D3 2026-12-24 VoidTraveler leaves gate inspections and assignments.
D4 2026-12-24 route_hash drops a null subtype.
D5 2026-12-25 U2a, U2c: third hop refused at every writer.
D6 2026-12-27 O1 punch fold parked. O2 CAR holds NCR until closed. O3 impact out.
D7 2026-12-27 O4 issue has own record/sign commands. O5 waived earns no credit; signed waive needs word.
D8 2026-12-27 NCR/CAR v1: plain steps; disposition and concurrence are gates (PLANCHECK-r2 F1, F2).
D9 2026-12-27 G1 resolves reinspections at read time: no event, no rebuild for travelers.
D10 2026-12-27 `propose_issue` moved into Q3 (inside the security review range).
D12 2026-12-27 R008: an `ncr`, `car` or no-subtype route ends in a signed plain step `close` (closes D11).
D13 2026-12-28 Q3 split: Q3a (void, hold, agent proposal), Q3b (step acts, screens). Outline deleted.
D14 2026-12-28 The hold reads `about_id`, no viewer: a child's root equals its parent's, pinned by test (Q3a).
D15 2026-12-28 Issue step evidence is chosen by the server since the last sign; no picker (Q3b).
D16 2026-12-28 A sign from the issue covers the evidence shown, at the traveler version shown; newer is stale (Q3b step 4, orchestrator).
D17 2026-12-28 What a person signs is carried by the offer (`shows`, `carries`), not by the kit declaration: the declaration stays as it is (K6, orchestrator; owner review PENDING).
D18 2026-12-28 Kit conformance takes reasoned exemptions `<Command> version` and `<Command> offers`; offered-then-refused is never exempt (K6, orchestrator; owner review PENDING).
D19 2026-12-28 An act on an issue step never guesses its step: screens carry the step they drew, the command line and API name it. A guessed step let a form sent twice record the next step (Q3b review F3).
D20 2026-12-28 A step that names `sign` is confirmed or waived only after every included step before it is (wave review F2).
D21 2026-12-28 An edit of an issue that needs a step the traveler left out is refused until a controller adds the step (wave review F4; Q20).
D22 2026-12-29 A certificate is any available PDF or image of the instrument that no calibration in force uses, taken only when its id is named (U4a review F2, F11; replaces the window of the spec).
D23 2026-12-29 A correction keeps the interval of the entry it replaces; a failure is never dated before the newest entry (U4a review F4, F8).
D24 2026-12-29 An agent is given no instruments in an inspection: the instrument register is closed to agents (U4b, orchestrator).
D25 2026-12-29 Each calibration failure keeps its own window of readings to review; a later failure hides none (U4b review F3).

## SEC
DONE review 2026-12-29 at 005b56f1b: F1 to F4 MD, SR2; no leak, no sign word bypassed.
Wave review 2026-12-28 at a602bcbe8: F1 HI, F2 F3 F4 MD, F5 F6 LO open, SR1; no leak, no step passed without its word or by its doer.
F1 MD fixed@cdb0829fb U1a impossible `due_on` dates stored for good
F2 MD fixed@cdb0829fb U1a four guards without a failing test
F7 MD fixed@7b23107a8 Q1 waive of `fix`/`concur` before signs (D11, D12)

## OPEN
Q1 route format: `sign` is one word; default approve. needs owner raised Q1
Q2 `TravelerSubject.blockers` field; default approve. needs owner raised Q1
Q3 words `quality.ncr.disposition`, `quality.issue.close` (any quality controller until row 9); default approve. needs owner raised Q1
Q4 publish `co.acme.quality-routes@1.0.0`; default approve. needs owner raised t2
Q5 ADR amendments `ADR-AMENDMENTS.md`; default accept. needs owner raised r2
Q6 U1a gates: schema, record type, numbering, two words, subject link; default approve. needs owner raised U1a
Q8 Q3a: word `quality.issue.void`, event `Issue.Voided`, MCP allow `propose_issue`; default approve. needs owner raised Q3
Q9 one holder of the words raises a critical NCR, waives and closes alone. Allowed, or a second person? default allowed. needs owner raised Q1
Q10 G3 adds an optional checklist `code`; a gate takes only its step's code. default yes (schema, review PENDING). needs owner raised G2
Q11 voiding an open CAR releases its NCR (controller, reason). default yes. needs owner raised r9
Q12 a CAR names one NCR; added links hold nothing; several NCRs need one CAR each. default accept. needs owner raised r9
Q13 issue step evidence: newest form and new photos since the last sign, no picker (web traveler page picks). default yes. needs owner raised r9
Q14 The demo project has no quality routes adopted: `tl quality raise` answers "no route is in force" until an admin publishes and adopts `co.acme.quality-routes@1.0.0`. default: the seed adopts it with Q4. done with Q4
Q15 may a person sign an issue step whose form they filled in, when another person recorded the step? Today yes: the route counts the recorder as the doer; the signer now sees whose form it is. default: stays. needs owner raised Q3b review F7
Q16 U4b: in `hard` mode, is a reject or conditional reading with a bad instrument refused too? default no: a failed result is a safety fact, recorded with a warning. needs owner raised r10
Q17 U4b: no `issue-calibration` route in force when a calibration fails. default the failure is still recorded, no issue, raised by hand later. needs owner raised r10
Q18 U4b: results already recorded or verified with a failed instrument. default nothing by itself: the impact read lists them, a person decides in the CAL issue. needs owner raised r10
Q19 U4a: any project user may attach the file a controller takes as certificate; default accept: the controller is shown name and uploader and names the file (D22). needs owner raised r10
Q20 raising an issue from minor to critical needs client concurrence: refuse the edit until a controller adds that step? default yes (D21). needs owner raised wave review F4
Q21 reopening a signed step (a new disposition) leaves later signatures, such as client concurrence, standing. default: stays, the controller reopens them too. needs owner raised wave review
Q22 a reading back-dated to before a known failure is recorded without a warning; the impact read lists it. default stays. needs owner raised U4b review
Q23 may the person who fixed a deficiency confirm its check, when somebody else recorded the check? default yes: the rule is per step. Barring it is an engine change. needs owner raised t7 review
Q24 may one controller waive both steps of a deficiency, with reasons, and so close it alone? default yes, as for any route. needs owner raised t7 review
Q25 an inspection step on an issue's route (a company edition; none is shipped) is confirmed by its inspection, also before the fix or for a fix that was redone. Order it too, with a way to inspect again? default yes, as its own piece before such a route is published. needs owner raised SR2a review

## NEXT
1. SR2a and SR2b are being built (`SR2-done-review-fixes.md`); until SR2b is in, use a full `projections rebuild`, not `--only`.
2. DONE: whole suite, security review with U4b's six questions, `docs/reports/P2-QUAL.md`, STATUS line, learnings.
3. Owner packet: every open Q above before any trunk merge.

## REFS
`PLANCHECK-r2.md`, `ADR-AMENDMENTS.md`, reports `docs/reports/P2-QUAL/`.

## TRAPS
Kit register and new routes may move TUI or permission snapshots: report, never refresh. Old dev ledgers with issues need `projections rebuild --only quality_issue` (G1).
