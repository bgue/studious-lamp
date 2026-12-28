# P2-QUAL Q4: the demo, the wave security review, then U4a and U4b   kind: piece   review: full   tier: builder

Base `p2/register` with Q3b and G3 merged. Branch `p2/register-q4`, worktree `/home/user/wt/register-q4`. Nothing beside it but the security review.
**Not touched:** the viewer paths and `test_web_imports.py`. No baseline, pin manifest or permission snapshot refreshed. No file under `packages/` changes: a fault found is reported, not fixed here.

## Demo `dev/demos/P2-QUAL.sh` with driver `dev/demos/p2_qual_demo.py` (`just demo P2-QUAL`)
Pattern of `dev/demos/P2-REGISTER.sh`: `TL_DEMO_BACKENDS` (default "sqlite postgres"), `CLAUSES`, one `PASS clause N:` line after its check. Two controllers, one user, one read-only person, one agent.
| N | Proves | Surface |
|---|---|---|
| 1 | publish `co.acme.quality-routes@1.0.0` and adopt it | API |
| 2 | raise a major NCR against a work record; key, traveler, stage | CLI or API |
| 3 | disposition: form sent and step recorded; the doer and a holder of one word cannot sign; a second controller signs; client concurrence | API, `SignIssueStep` |
| 4 | correction with a photo, verification, both from the issue | web form for one, API |
| 5 | a CAR raised against the NCR: `close` refused as waiting; CAR walked to Closed; NCR closes | API |
| 6 | second NCR with a CAR voided with a reason: released; then `VoidIssue` of an NCR | API |
| 7 | the register, list `open`, and its export have the same rows | CLI |
| 8 | an agent proposes an issue, a person accepts; the agent cannot act on a step | MCP |
| 9 | the work record is restricted: issue, CAR, traveler, cards, history, export answer the low reader and the agent as never-made ids | CLI, API, web, MCP |
After G3 the demos P2-RT1, P2-REGISTER, P2-INSP and P2-PUNCH run once too; their results are in the report.
Gates: `just check`; `just demo P2-QUAL` on both; `just gate dev/tests`; `just pins`. Report `docs/reports/P2-QUAL/Q4.md`, at most 60 lines.
The orchestrator runs the whole suite once, at increment DONE (after U4b).

## Wave security review (one, fresh, at most 450 k tokens; beside the demo)
Range: the P2-QUAL merges from U1a (`45cb3384a`) to the Q3b and G3 merges on `p2/register`; diff only those merges, not the P2-REQ1 work between them. Findings `F<n> <HI|MD|LO> file:line`.
Questions:
1. Does any surface tell a reader who may not see the root that an issue, a CAR or a hold exists (counts, totals, cards, history, search, pickers, offers, errors, proposals, first answer and replay)?
2. Can an NCR reach Closed while a CAR or NCR raised against it is Open, by any command: route commands sent directly, assignment, verify of a gate, generic commands, a proposal, rebuild?
3. Can a signed step be passed without both words, or by its doer: waive, add, reopen, the issue commands against the route commands?
4. Can evidence of another subject, an unreadable record or a stale attempt be taken by the server's choice (Q3b step 3)?
5. Can an agent do anything but propose a raise?
6. Can a gate pass on another checklist than the step names (retire and recreate a code, revision, reinspection, old ledger)?
7. Are Q9's one-person paths exactly the ones listed (raise, waive, void, close by one holder)?
Fixes: builder pieces or small tickets; the re-check reruns the reviewer's proofs on the fix commits only.

## Then
1. **U4a** instruments on the kit (`quality.Instrument`, ADR-0050 d8; calibrate and fail custom). Spec in the round after the review; edits `kit.yaml`, so never beside Q3b.
2. **U4b** after U4a: `quality.calibration.block_mode`, `instrument_ids` on the inspection result, the impact read, `CalibrationFailed` raising a `calibration` issue, and the route `issue-calibration`.
   It edits `handlers/inspection.py`, so after G3. Its own security questions join the DONE review.
