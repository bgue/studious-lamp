# P2-REQ1 STATE  r=3 base=528a57233 C=C2 ck=- gate=n/a wt=/home/user/wt/req1-plan3

## BOARD
S1  p mrg f 6e9535025 materials reads, dependency
S2  p mrg f 523f63ca5 event, start guard, demo stub
T01 t mrg f c985f92db quantity and unit
S3  p mrg f 5be3af865 fulfil and shortage
S4  p mrg f 7e34f5102 readiness check, seed
T06 t mrg f f9cc8bc9d stock() hidden places
C1  p mrg f 441de18ed feed cards, withdraw, payload refs
C2  p mrg f 150539c10 generic commands no longer go round a constraint's rules
C3  p mrg f d552157d1 links that hold, split drops no hold
T02 p mrg f 29ac798a1 fulfilment read-outs, five surfaces
T03 t mrg f bca9c94c3 tl req fulfil
S5  p mrg f 878c0ccb6 history ids, hidden pins, clause 8
R1  p mrg f a6aa73b2a finished work order no longer meets the material check (wave F1)
A1  p mrg f 745690ed0 an API edit keeps the fields it was not sent (wave F5)
R2  p disp f - a waived hold lets the package go Ready; after R1
T04 p mrg f e89e803eb docs, tour, clause 7, all ten

## DEC
D1 2026-12-27 Base p2/register; unit branches p2/register-req1-<unit>. README "Re-plan r1".
D2 2026-12-27 Q1-Q12 "use defaults" (APPROVALS 2026-12-19); ADR accepted in S2's commit.
D3 2026-12-27 Requisition.Fulfilled grows additively: shortage_qty stays, never written.
D4 2026-12-27 Material line: qty > 0, <= 3 decimals, <= 1e9; unit is the item's.
D5 2026-12-27 Materials surface also has item_facts and po_cover; pick_fifo takes uom.
D6 2026-12-27 Pick skips other units and hidden or voided lots, locations, MTO lines.
D7 2026-12-27 Own-package reservations first across all lots, then free stock.
D8 2026-12-27 Fulfil always appends Requisition.Fulfilled, also with nothing issued.
D9 2026-12-27 No shortage clear at start or completion; clear on full fulfil and cancel.
D10 2026-12-27 Fulfil reads materials as the lowest viewer: nothing stored is hidden from a reader.
D11 2026-12-27 PAYLOAD_REFS drops a pick classed later, quantities stay; residual accepted.
D12 2026-12-27 S3 one piece; MAX_ISSUES 200 in requisitions, asserted equal to materials.
D13 2026-12-27 Seeded material requisitions never serve an IWP; no named set.
D14 2026-12-27 coverage takes work_package_id; covered means available >= short quantity.
D15 2026-12-27 The readiness check also watches materials.StockLot.
D16 2026-12-27 Demo clause 7 moves to T04.
D17 2026-12-27 No ACTION_UI row for fulfil: web builds it with version=None and fails; TUI ignores it. README r3; Q1.
D18 2026-12-27 T02 and T04 are builder pieces; T02 also fills `tl req show` (clause 10). README r3.
D19 2026-12-27 Detail holds no id of a record hidden from the reader (`lines_json`, plain id columns). T02; review question 2 is answered.
D20 2026-12-27 taking away a link that a readiness check reads needs `core.constraint.waive`, hold or no hold (C3; gate A-REQ1-7).
D21 2026-12-27 the module whose check reads the link declares it (`held_links`); core enforces it once (C3).
D22 2026-12-27 `VoidDraft` of a draft RFI, `RemoveIwpScope`, `AssignMtoLines` and the requester's `CancelRequisition` end a hold by changing the plan, each a named act in the log: intended, no follow-up piece (C3 sweep F1 to F4).
D23 2026-12-27 `SplitIwp`: refused while a constraint no check raised is open; needs `core.constraint.waive` while a check's is; the new packages carry every held link, stale pins stay stale (C3 round 2; with gate A-REQ1-7).
D24 2026-12-27 `SplitIwp` evaluates the source read-only and asks the waive word when a check that does not pass names a record the split leaves behind. Moving scope by hand to a new package is a named act and stays free (C3 round 3).
D25 2026-12-28 Wave review F1: a requisition Done or Closed with a line not issued in full is `blocked`; the way on is a waive. S4 spec line "or state Done or Closed" is withdrawn. Gate A-REQ1-4 stays PENDING.
D26 2026-12-28 Wave review F2, F3, F4 go to DEFERRED: no materials record or work package can be classed today.
D27 2026-12-28 R1 found that a waived hold never let a package go Ready (every check, since P2-I5). R2: a `blocked` check whose raise is `suppressed` counts as passing, and a waiver covers the exact facts, record ids included. Gate A-REQ1-8 PENDING.
D28 2026-12-28 A1: a first answer keeps the events of the command's own stream, redacted; a caller who may not read what they just wrote still gets its id once (its replay is a 404). Reviewer agreed.

## SEC
F1 MD fixed@S3 Fulfilled payload ids unredacted (S2 review).
F2 LO fixed@S3 restricted-IWP start must answer as unknown id.
F3 HI open TransitionWorkflow and VoidRecord move a check-raised constraint without its words (older than this increment); C2.

## OPEN
Q1 ACTION_UI row asked for T03; default: none, deferred row in T04 (D17). needs orch raised T03
Q2 Panel and `tl req show` list picks (lot, location, qty), not only the design's line table; default: yes (clause 1). needs orch raised T02
Q3 `fields.lines_json` keeps item ids of unreadable items in the API body; default: leave, SR1 rules. needs orch raised T02
Q4 May a work package with no drawing pinned go Ready? Today yes: `documents_current` answers "no documents pinned" (n_a), so a package made by hand has nothing to hold it. default: stays. needs owner raised C3 re-check
Q5 A waived hold lets the package go Ready until the facts change (design R-P2-11, W3-5; not so in the code until R2). default: yes. needs owner raised R1

## NEXT
1. Dispatch T02 (builder) beside C1; gate A-REQ1-3.
2. T02 merged: dispatch T03 (ticket).
3. T03 and C1 merged: dispatch S5, then T04. Demo driver shared: serial.
4. Wave security review at DONE: range and six questions, README "Re-plan r3".
5. Orchestrator runs, never a builder: `just compat-update` (S2 event schema), `just pins-update` (FulfilRequisition permission row), openapi baseline at release only.
6. Human gates A-REQ1-ADR, -1..-7, -SEC: owner only, one APPROVALS line each.

## REFS
`T02-fulfilment-reads.md`, `T03-cli-fulfil.md`, `S5-hidden-pins.md`, `T04-docs-and-demo.md`, `C1-feed-and-withdraw.md`;
design `docs/build-spec/module-designs/req-1-stock-fulfilment.md`, ADR-0060 (with amendments).

## TRAPS
The plan worktree has no .venv; `just check` not run on plan commits (docs only).
Envelope-only items in tests have no project item row: T01 leaves such a line, S3 refuses its fulfil.
`fulfil_world.restrict` creates its class table: one call per database.
