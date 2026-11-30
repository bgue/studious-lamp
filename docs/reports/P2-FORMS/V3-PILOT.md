# P2-FORMS: process v3 pilot report

This report compares the process v3 pilot (P2-FORMS) with P2-PTW under process v2, so the owner can adopt, adjust or drop v3 (`docs/build-spec/process-v3.md`). The whole-suite gate (unit FG) is still running; its numbers read "pending (FG)".

## What was built
- Forms from start to finish (F1a, F1b, F1s, F2, F3, F4): publish a template, fill and submit from the CLI, drafts and resume, controller review,
  MCP tools, a web fill page, signed-in intake (codes, queue, accept, reject, purge), terminal log and fill screens, inspections and permits filled by form.
- For every module: `tl report <module>` with 28 reports (P0 17, P0b 8, P0c 3). The per-row hidden-record check became one statement, taking `requisition_list`
  from 86.7 s to 0.28 s (P1). New `just gate-changed` and `dev/commit-check.sh` (P2).
- Follow-ups: error rows for forms, permits and QR (FX). A form submission can never be the subject of another record (FN1, from the wave review). Docs, runbook
  and tour shots (F5, partial, 2 gaps DEFERRED).
- `just demo P2-FORMS`: clauses 1 to 11 PASS on SQLite and Postgres.

## Process v3 in one paragraph
The first unit is a thin slice on the full demo project, and its demo script is the acceptance test for every later unit. Units take the place of
tickets: 5 to 8 per module, each with a spec of at most one page, built by one builder in one sitting. The orchestrator writes the specs and there are
no supervisor rounds. Each unit gets one full review in a fresh context. A security review is added only where a unit touches confidentiality, access
or a public route, and one wave review runs at the end. Every unit's gate includes a speed budget: each list read stays under 1 s on the full demo
ledger. Each unit runs a fast changed-files gate; the whole suite runs once at DONE. Unit reports are at most 15 lines. The orchestrator may make
fixes of up to 30 lines itself. One board, one integration branch.

## Metrics
| Measure | v3 (P2-FORMS) | v2 (P2-PTW) |
|---|---|---|
| Units / tickets | 14 units merged, FG running; plan had 11 (P0c, FX, FN1 added) [1] | 24 tickets [2] (23 ticket files plus T04-FX [3][6]) |
| Spec and report lines | specs 493 (14 files), unit reports 178 (14 files) [4] | tickets 1,881 [2]; reports 1,141 (23 files) plus T15 59 [5] |
| Review rounds per unit | one full or lite review each; 5 reviews or re-checks beyond the first [1]; extra fix rounds P0 3, P0b 2, P1 1, P2 1, F1s 1 [1] | not recorded (T04 needed a second attempt for a review finding [5]) |
| Findings per unit | not recorded for every unit; counted: F1a 5 LO, F1b 3 LO, F2 3 LO, P0c 4 LO, P2 8 (7 fixed) [1][4] | not recorded |
| Security findings HI / MD / LO | HI none recorded; MD 2: wave F1 (N1) fixed by FN1, F4 sec F1 (intake code hash on `/events`, a base issue) DEFERRED to S6; LO: F1s 3 fixed, F4 3 fixed, F3 fixed (count not recorded), P0c 2 left as notes [1][4][7] | HI none recorded; MD 1 (S3 F1) fixed; S2 F1-F7 not graded (6 fixed, 1 accepted) [5][6] |
| Orchestrator fix lines | 2 commits labelled rule 8, docs only: 7977a704 (+13/-27), 23ad8acc (+4/-1) [7] | not recorded |
| Owner decisions | 5 (D40-D44, 2026-11-17 to 2026-11-19) [1] | 1 (D15); 3 still open for the owner (Q2, Q7, Q9) [6] |
| Handoffs and rulings | 19 handoffs (5 dispatch, 9 resume, 5 extra reviews), 7 rulings [1] | demo alone 4 dispatches [2]; total not recorded |
| Late surprises | 0 [1] | 1 named: the gastest TypeError, found only by the demo [2] |
| Demo time | full P200 ledger; SQLite clause 7 175 s, 8 106 s, 9 47 s, 10 81 s [1]; Postgres run 30 min, 1,253 s of it building the ledger (F1a) [4] | full run about 25 min on both backends, small P123 ledger; clause 8b blocked [5] |
| Postgres list-read median | <= 0.137 s at a894b1d0 [1] | not recorded |
| Gate attempts to green | not recorded per unit. `just gate-changed` stopped at the deferred wheel-count pin in P2, F1a, F1b, F1s, F3, F4 and on the lock in P0c; steps were then run by hand [4] | not recorded per ticket; reruns named in S1, S2, T02 (blocked), T04, T09 [5] |
| Whole-suite gate | pending (FG) | not recorded (IP DONE step 3b) [6] |

Sources: [1] `docs/tickets/P2-FORMS/STATE.md` (BOARD, DEC, METRICS); [2] `docs/build-spec/process-v3.md` §1; [3] `docs/tickets/P2-PTW/`; [4]
`docs/reports/P2-FORMS/V3-*.md`, `docs/tickets/P2-FORMS/v3/`; [5] `docs/reports/P2-PTW/*.md`, `docs/reports/P2-IP/PTW*.md`, `docs/reports/P2-IP/PTWT15.md` on branch
`p2/ptw-t15-demo`; [6] `docs/tickets/P2-IP/STATE.md` (the PTW board; no PTW increment report or STATE.md exists); [7] `git log 316c5a02..p2/v3-forms`.

## What worked
- Demo first held. Every unit ran the module demo; clauses 1-11 pass on both backends with 0 late surprises [1]. PTW found its gastest TypeError only at the demo [2].
- The speed budget as a gate: the per-row check went from 86.7 s to 0.28 s and its statement from 106,585 B to 11,066 B (V3-P1). Later units stayed under 1 s (F1a top 0.905 s).
- Less paperwork: 493 spec and 178 report lines, against 1,881 ticket and 1,141 report lines for PTW. Owner questions were answered within two days (D40-D44).
- Five-reader walks in every surface unit (F1a, F1b, F1s, F2, F3, F4), with mutants killed. Unit security reviews found LO issues only.

## What didn't
- `just gate-changed` never ran from start to finish. The deferred wheel-count pin (27 vs 21) and base-red tl-api tests stopped it in 6 units. Builders then ran it in parts, and runs were OOM-killed in F1a, F2 and F4 [4].
- A confidentiality gap across modules (N1) was raised only as a note in P0c. It was fixed in wave 5 by an extra unit (FN1) [4].
- The report limit was not held: FN1 is 44 lines, and the orchestrator trimmed P0c (7977a704). F5 ended PARTIAL with 3 blocked items [4].
- Demos and Postgres gates are slow. Each `tl` call costs about 6 s of start-up (F1a), and the P1 `gate-pg` run hung for 3,600 s because there is no per-test timeout [4].

## Recommendations for the next increment
1. Before dispatch, fix the wheel-count pin and the base-red tl-api tests, or get a ruling on them, so `just gate-changed` can run to green.
2. Add the per-test timeout to `gate-pg` that rule 7 asks for; `dev/gate.sh` has none (V3-P2).
3. Give the first unit that adds a type able to be a subject a security row for hops across modules; do not leave it to the wave review.
4. Run demo clauses in-process or cut `tl` start-up, so a demo run fits inside a unit's fast gate.
5. Record gate attempts and findings by severity for each unit in the board's METRICS line, so the next comparison has numbers on both sides.
