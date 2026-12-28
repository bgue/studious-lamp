# P2-QUAL G1: a gate step follows the newest reinspection   kind: piece   review: full
Base `p2/register` with U1a and Q1 merged (same route files). Branch `p2/register-g1`, worktree `/home/user/wt/register-g1` (cut from `p2/register-q1`, which passed review).
Implementer: `builder`. Beside: Q2, t2. Before Q3. Fault in what is built (weld and pour travelers), PLANCHECK-r2 F1.
Not touched: `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, the viewer pages of tl-web (owner's work).
Never edit `packages/tl-web/tests/test_web_imports.py`. No baseline, pin or permission snapshot refreshed.

## The fault
`ReinspectInspection` (`quality/handlers/inspection.py`) plans a new inspection; the traveler keeps the old id (`gate_inspections_json`),
so the step stays `failed` (`route/readiness.py` `_base_state`); `WaiveStep` and `AddStep` refuse inspection steps. Today the only way on is
`VoidTraveler` plus a new traveler, which loses every confirmed step.

## The rule (one pure function, `current_inspection`, over the stored inspection and all its reinspections, transitively)
1. any of them Verified with result `accept`: the oldest such (a passed gate never un-passes);
   and an accept is not verified while a newer, not cancelled inspection of the same chain has a recorded result other than `accept` (review F1): the way on is to reinspect the newer one;
2. else the newest (largest id) that is not Cancelled;
3. else the stored one.

## Recovery of an existing traveler
Read side only for travelers: no new event, no rewrite, no rebuild. A traveler with a failed step follows the reinspection as soon as this is
deployed, including one already planned. If none is planned: a holder of `quality.inspection.plan` runs `ReinspectInspection` on the failed
inspection, `quality.inspection.record` schedules and records it, `quality.inspection.verify` verifies. The doer never confirms own work:
only the verify of the current inspection confirms the step, and `VerifyInspection` refuses its recorder.
Issue rows: `stage` is a projection; a development ledger that already has issues runs `tl projections rebuild --only quality_issue`.

## Steps
1. `route/readiness.py` `inspection_facts`: one statement, `WITH RECURSIVE chain(head, id)` over `cur_quality_inspection.reinspection_of_id`
   (portable SQL, SQLite and Postgres; indexed), joined to `cur_core_record`; group by head, apply the rule; keys stay the stored ids.
2. `route/views.py` `_INSPECTIONS_SQL` in `steps_of`: the same chain in the same single statement, the class filter as now on the rows chosen
   from; the step shows the current inspection's state, result and key. The statement count of `tests/test_views.py` does not grow.
3. `route/subject_reads.py` `work_ever_confirmed`: confirmed when any inspection of any chain is Verified (a reinspection takes nothing back).
4. `quality/projectors/issue.py`: a step keeps `inspections: {id: result}`; handle `Inspection.Planned` whose `reinspection_of_id` is in it
   (add the id), `ResultRecorded` (its result), `Verified` (`passed` when that result is `accept`; never set back to false).
5. From the U1a review: an issue traveler whose last open step is a gate stays Open when that gate is verified last (all steps passed, stage null).
   Say which command completes it and test it; if that needs an event or a change to the traveler projector, stop and report. Step 4 can also drop the `LIKE` scan in `projectors/issue.py`.

## Tests (`route/tests/test_reinspection.py`, `quality/tests/test_issue_reinspection.py`; each fails without the change)
- Pure function: none; one planned; reject, reinspect, accept; two siblings; a newer cancelled; all cancelled; accept then a newer planned.
- Pour traveler: reject the hold, reinspect, schedule, record: step `done`; verify by the recorder refused and step not confirmed; by another:
  `confirmed`, `pour` ready, list and detail show the new key, `work_ever_confirmed` true.
- A conditional result, then reinspection: same. A second reinspection of the old reject after the accepted one does not reopen the gate.
- Reinspection planned before the traveler is read again (no rebuild) recovers it; `rebuild_projections` gives the same rows.
- Issue with and without `about_id`: `stage` moves past `verify` on the accepted reinspection; `--only quality_issue` rebuild equals live.
- Restricted item: the lowest reader still gets the missing answer for traveler and reinspection.
## Mutants (sentinel plus 5)
Rule 1 removed; cancelled not skipped; only one level of the chain followed; `work_ever_confirmed` reads stored ids only; projector sets `passed` from any verified result.
## Stop
The recursive statement fails on either database; a fix needs a new event or a change to the traveler projector; `require_short_chain` refuses the reinspection of a gate inspection (report which shape).
## Gates
`just check`; `just gate packages/tl-modules/route/tests packages/tl-modules/quality/tests packages/tl-modules/assign/tests packages/tl-modules/techreg/tests tests/confidentiality`;
`just gate-pg packages/tl-modules/route/tests packages/tl-modules/quality/tests`.
Report `docs/reports/P2-QUAL/G1.md`, at most 60 lines.
