# P2-QUAL report: quality issues on routes, instruments and the calibration block

Status: done on `p2/register` (merge to main waits for the tranche release). Written 2026-12-29 from `docs/tickets/P2-QUAL/STATE.md`.
Contracts: ADR-0050 and ADR-0051 with the lines of `docs/tickets/P2-QUAL/ADR-AMENDMENTS.md`.

## Objective
A project raises an NCR, a CAR, a surveillance report, a deficiency or a calibration finding as one `quality.Issue`. Its states are the
steps of an adopted route; who did a step never confirms it; a sign word guards the disposition and the close. An open CAR holds its
NCR. Instruments carry their calibrations, and a failed one shows the readings it puts in doubt. A hidden issue answers as missing.

## What shipped
- 22 board items (19 builder pieces with two fix pieces, 3 tickets), all merged, none abandoned.
- Issue register and step acts on API, CLI, terminal, web and MCP; an agent only proposes.
- Package `co.acme.quality-routes`, editions 1.0.0 to 1.2.0: five routes and their forms; in force on the demo project.
- Instrument register, setting `quality.calibration.block_mode`, `tl insp impact`, one calibration issue per failure.
- Routes in general: gates follow the newest reinspection, a verified gate completes its traveler, a step can be waived or added.
- Older faults found on the way and fixed: a partial projection rebuild left records that refused every command or brought removed values
  back; a stored body changed without an index field locked its record.

## Checks
- Full hosted run 52570237944 on `503582dfc`: every job passed. What came after is one condition in the rebuild (91 tests on both
  databases, dev MCP 8) and documents; the push of `p2/register` runs everything again.
- `just check`, `just pins`: pass. Demo `just demo P2-QUAL`, nine clauses: pass on SQLite and Postgres (2026-12-29).
- Mutants: each piece ran a sentinel and its targeted ones; the one survivor (SR2a) is equivalent.

## Security
- The stronger tier read every piece with access or confidentiality in it, the first wave (F1 HI, three MD, two LO; fixed in SR1) and the
  whole at the end (F1 to F4 MD, no leak, no sign word bypassed; fixed in SR2a and SR2b, both reviewed).
- No open HI or MD. Open by decision: a step passed by its inspection is outside the order rules (Q25; no shipped route has one).

## Owner gates, all PENDING
Schemas and record types (Issue, Instrument, checklist `code`), numbers `NCR CAR QSR DEF CAL INST`, the new access words, route format
`sign`, `TravelerSubject` fields `blockers` and `ordered`, hand-written permission entries, MCP allow `propose_issue`, the three package
editions, D17, D18, ADR lines, `just compat-update` for `Issue.*`, `Instrument.*` and the new optional event fields. Lines in
`docs/reports/APPROVALS.md`.

## Questions for the owner
Q1 to Q6, Q8 to Q13, Q15 to Q25 in STATE.md, each built with its default. Worth a decision before site use: Q20 (critical needs a
controller first), Q23 (who fixed may sign the check), Q24 (one controller waives a deficiency closed), Q32 (agents and closed records).

## Deviations
The punch fold is parked until the owner's viewer work is done; punch keeps its own engine. Impact fields, `LinkAffected` and the escalation
field were dropped. ITP reads, the issue QR card and report rows were not built (DEFERRED).

## Learnings
L-P2-QUAL-1 to L-P2-QUAL-4.
