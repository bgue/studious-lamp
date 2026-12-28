# P2-QUAL STATE  r=8 base=852e8988b C=C0 ck=- gate=n/a wt=/home/user/wt/qual-plan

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
G2 p mrg f c1066ccc2 a verified gate completes and credits; part 2 to G3
G3 p todo f - checklist code, named checklist on a gate (schema); after the plan round
Q3 p todo f - outline only; spec after Q1, Q2
Q4 p todo f - demo, both databases, one security review U1a-Q3
U4a p todo f - after Q4
U4b p todo f - after U4a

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
D11 2026-12-27 No release holds U1a without Q1: before `sign`, a controller may waive `fix` and `concur` of a critical NCR (needs a site's own `issue-*` route). LIFTED 2026-12-28: Q1 merged; R008 wants a signed `close` on every published NCR/CAR route.
D12 2026-12-27 R008 refuses an `ncr` or `car` route (or one without a subtype) that does not end in a signed plain step `close`; this closes D11.

## SEC
F1 MD fixed@cdb0829fb U1a impossible `due_on` dates stored for good
F2 MD fixed@cdb0829fb U1a four guards without a failing test
F7 MD open Q1 waive of `fix`/`concur` on an issue traveler before signs (release stop, D11)

## OPEN
Q1 route format: `sign` becomes one word; default approve. needs owner raised Q1
Q2 `TravelerSubject.blockers` field (route module interface); default approve. needs owner raised Q1
Q3 words `quality.ncr.disposition`, `quality.issue.close` (controller; any quality controller signs either until row 9); default approve. needs owner raised Q1
Q4 publish `co.acme.quality-routes@1.0.0` (2 routes, 7 forms); default approve after Q1. needs owner raised t2
Q5 ADR amendments `ADR-AMENDMENTS.md`; default accept. needs owner raised r2
Q6 U1a merge gates: schema, record type, numbering, two words, subject link; default approve. needs owner raised U1a
Q7 Q2 adds `/issues` routes: permission snapshot entry if one is needed; default approve. needs owner raised Q2
Q8 Q3: word `quality.issue.void`, MCP allow line `propose_issue`; default approve. needs owner raised Q3
Q9 one holder of the words may raise a critical nonconformance, record nothing, waive every step they did not do and close it alone (probed). Allowed (small sites have one controller), or a second person for critical ones? default allowed. needs owner raised Q1 review
Q10 A gate can be inspected on any published checklist: the route names a code, `quality.Checklist` stores none. Add an optional `code`, kept by revisions, and refuse another checklist for a gate? default yes (schema, owner review PENDING). needs owner raised G2

## NEXT
1. Orchestrator: gate, review, merge U1a; its report must describe 76ef24ea3, not the blocked first run.
2. Cherry-pick or merge this plan branch (p2/register-qual-plan) before dispatch.
3. Dispatch Q1 and Q2; then t2 and G1 when Q1 merges.
4. Next round: full Q3 spec, Q4.
5. Owner packet: Q1 to Q8 before any trunk merge.

## REFS
`PLANCHECK-r2.md`, `ADR-AMENDMENTS.md`, `provided/` (t2 files; checked against the U1a tree with `sign` removed), `docs/reports/P2-QUAL/U1a.md`.

## TRAPS
`p2/register-u1a` is read-only for planners. Kit register and new routes may move TUI or permission snapshots: report, never refresh.
