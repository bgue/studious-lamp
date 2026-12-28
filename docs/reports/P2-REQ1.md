# P2-REQ1 report: material requisitions fulfilled from stock

Status: done on `p2/register` (head `16604a4ff`; merge to main waits for the tranche release). Written 2026-12-28 from
`docs/tickets/P2-REQ1/STATE.md`. Contract: ADR-0060 (with amendments); ADR-0010, 0016, 0024 lines.

## Objective
A storekeeper fulfils an approved material requisition from stock lots, oldest first, in part and then in full. What is
short becomes a constraint that blocks the start and names a PO line or a purchase need. The IWP the requisition serves is
not ready until it is met. What a reader may not see answers as missing. Quantities go to cost codes; no money moves.

## What shipped
- 13 builder pieces (S1 to S5, C1 to C3, T02, T04, R1, A1, R2) and 3 tickets (T01, T03, T06); all merged, none abandoned.
- `FulfilRequisition` (two words: `requisitions.fulfil` and `materials.move`; never an agent), `tl req fulfil`, fulfilment
  read-outs on API, CLI, TUI, web and MCP, readiness check `requisitions_fulfilled`.
- Found on the way and fixed, all older than this increment:
  - generic commands went round a constraint's rules (C2); a hold could be ended by taking away the link its check reads (C3);
  - a finished work order met the material check with material short (R1);
  - an API edit that left a field out emptied it (A1);
  - a waived hold never let a package go Ready, be signed off or issued (R2): a waiver now holds while the facts stay as
    waived, and a sign-off counts only when given after the package last became Ready.

## Checks
- Full hosted run 52331085523 on `0da356078` (the merged tree but for two docs files): every job passed.
- Demo `dev/demos/P2-REQ1.sh`, ten clauses: all pass on SQLite and Postgres (2026-12-28, `16604a4ff`).
- Mutants: each piece ran a sentinel and its targeted ones; no survivor (piece reports).

## Security
- Reviews on the stronger tier: the wave review (F1 fixed by R1, F5 by A1, F2 to F4 in DEFERRED; it held S5 too), and one of its own for S2,
  S3, S4, C2, C3, T02, A1 and R2. R2: 4 HI, 3 MD, 4 LO fixed; the re-check found 3 LO.
- No open HI or MD but the two R2 findings recorded with the owner's gate: an improvement ends a waiver too (F7), and an open
  hold keeps the facts it was raised with (F8).

## Owner gates, all PENDING
A-REQ1-1 (event schema, start guard), 2 (materials reads), 3 (access, refusals), 4 (readiness, tightened by D25), 5 (withdraw
needs the waive word), 6 (generic commands refused on a constraint), 7 (links that
hold need the waive word), 8 (a waived hold opens Ready, sign-off and issue; `CheckResult.facts`). Questions Q4 (a package with
no drawing pinned may go Ready), Q5 (a waiver lasts until the facts change), Q6 (sign-off on restricted drawings).
`just compat-update` for `Requisition.Fulfilled` stays with the owner.

## Deviations
D12 S3 stayed one piece. D16 demo clause 7 moved to T04. D17 no fulfil button on web or TUI. D25 the design's line "a Done or
Closed requisition passes" is withdrawn. Six pieces (C1 to C3, R1, A1, R2) were not in the plan: reviews found their causes.

## Open, in `docs/build-spec/DEFERRED.md`
A fulfil button; shortage before the first fulfil; reserving at approval; movements naming their requisition; comparable waived
facts (R2 F7, F8, F12); waived checks in the lake; readiness cost of a large receipt.

## Learnings
L-P2-REQ1-1 and L-P2-REQ1-2.
