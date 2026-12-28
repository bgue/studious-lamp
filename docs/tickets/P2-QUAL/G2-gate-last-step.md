# P2-QUAL G2: a gate as the last step completes any traveler and its credit   kind: piece   review: full   tier: builder

Base `p2/register` with G1 merged. Branch `p2/register-g2`, worktree `/home/user/wt/register-g2`. Before Q3.
Not touched: `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web, `test_web_imports.py`. No baseline, pin manifest or permission snapshot refreshed.
Read: ADR-0040, 0050, 0051; docs/reports/P2-QUAL/G1.md; `route/handlers/confirm.py` (`complete_after_gate`, `recompute_for_traveler`), `quality/handlers/inspection.py` (`handle_verify_inspection`, schedule), `route/readiness.py` (`read_chains`).

## The faults (G1 review answer 7 and answer 1; both older than G1)
1. A traveler of a scope item whose last open step is a gate stays In progress when the gate is verified, and `VerifyInspection` never recomputes earned credit: proved on both databases (stored IWP progress 60.0, live figure 100.0). The finished traveler can still be voided, and credit drops to 0.
2. `ScheduleInspection` takes any published checklist: a (re)inspection of a gate can pass on an easier checklist than the route step names. By reading.

## Build
1. The verify finds the traveler by the head of the chain (a reinspection counts) for every subject type, completes it when every step is confirmed or waived (the G1 path, with its blocked and linked rules) and recomputes the credit in the same unit of work, exactly as `ConfirmStep` does. Also when the traveler is not completed: a gate in the middle changes credit when the step carries a share.
2. An inspection that a route step planned is scheduled only on the checklist the step names, in its current published revision or a later one; its reinspections too. The refusal says which checklist. An inspection with no route step stays as it is. First list who schedules such inspections today (seeds, demos, tests, web form): when a shipped flow needs another checklist, stop and report.
3. A ledger from before: say what heals an already verified gate (a command people have, or `projections rebuild`); no new event.

## Tests (both databases)
Each subject type (scope item, register item, issue): gate last, gate in the middle, reinspected gate; stored progress equals the live figure after the verify; a finished traveler refuses `VoidTraveler` as after `ConfirmStep`; a hidden item; a blocked traveler; live equals rebuild. Checklist: the named one, a later revision, another one, a reinspection with another one.
Mutants (sentinel plus 5): recompute left out; completion only for issues; head of chain not used; checklist rule dropped; the rule skipped for reinspections.
## Gates
`just check`; `just gate packages/tl-modules/route/tests packages/tl-modules/quality/tests packages/tl-modules/techreg/tests`; awp progress tests in a run of their own; `just gate-pg` on route and quality; `just pins`.
## Stop
A new event or schema change; a shipped flow that needs another checklist; statement counts of `VerifyInspection` that grow with the project.
Report `docs/reports/P2-QUAL/G2.md`, at most 60 lines.
