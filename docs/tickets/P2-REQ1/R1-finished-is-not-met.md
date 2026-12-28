# P2-REQ1 R1: a finished work order does not meet the material check   kind: piece   review: full   tier: builder

Base `p2/register` with S5. Branch `p2/register-req1-r1`, worktree `/home/user/wt/register-req1-r1`. Gate A-REQ1-4 (owner review PENDING). Wave review F1 (HI).
Not touched: model and drawing viewers (`packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web, `test_web_imports.py`). No baseline, pin manifest or permission snapshot refreshed.

## The fault (proved on both databases)
A material requisition of 4 with no stock blocks its work package. A plain user starts and completes its work order, nothing is issued, and `requisitions_fulfilled` answers `ok`: the hold is cleared with no waive word. `readiness.py` counts Done and Closed as met.

## Build
1. `tl_mod_requisitions/readiness.py`: met is only "every line `fulfilled_qty` >= `qty`". A requisition Done or Closed with a line short is `blocked`, whatever stock, receipt or PO line could cover it: it can no longer be fulfilled (`states_for("FulfilRequisition", MATERIAL)`), so nothing would ever change `pending`. Check that claim in `actions.py`; if Done can be fulfilled, stop and report.
2. Text: `; {k} finished with material not issued`, before or beside the short text, counts only. `count_ok` and `resolve_via` as today. Version `"2"`; say what a version change does to stored results and to a waived hold (facts hash).
3. The way on is a person with `core.constraint.waive`: clear with a reason, and the same facts do not raise it again. Prove it for this check, and that the package then goes Ready.
4. Find the other ends of the same road: a line of quantity zero, an edited requisition, a work order cancelled, a requisition closed by hand, a work order with no requisition event watched (is the evaluation queued when only `WorkOrder.*` or the requisition's `Workflow.Transitioned` moves?). Report each in one line.
5. The runbook line in `docs/runbooks/requisitions.md` belongs to T04 (it was told). ADR-0060 decision 6: one amendment line, "owner review PENDING".

## Tests (both databases)
Change `test_ok_by_state` to the new rule. Done and Closed, short and full; Done, short and coverable; started and completed by a plain user end to end with the engine (constraint stays Open); waive, then Ready; partial issue then Done. Demos: `just demo P2-I4`, `CLAUSES` of `dev/demos/P2-REQ1.sh`; a seeded package that turns not ready: list it, do not weaken the check.
Mutants (sentinel plus 3): Done counts as met; Closed counts as met; coverable Done answers `pending`.
## Gates
`just check`; `just gate packages/tl-modules/requisitions/tests packages/tl-modules/materials/tests tests/tools`; awp tests in a run of their own; `just gate-pg packages/tl-modules/requisitions/tests`.
Report `docs/reports/P2-REQ1/R1.md`, at most 50 lines.
