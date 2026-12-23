# S16 a saved readiness answer does not outlive its day   kind: piece   review: full   base: p2/kit

## Finding (S14d re-review, read in the code 2026-12-23; safety; older than S14)
`SignOffIwp` and `IssueIwp` (`tl_mod_awp/handlers/signoff.py`, `_require_ready`) trust `cur_awp_readiness.ready`. That row changes only
when an event makes the follower ask for a new evaluation. Nothing asks when only the date moves: `scaffold.inspections_due` has no
production caller. So an IWP that turned ready while its scaffold was in date can be signed and issued after the inspection lapsed.
The same holds for every check that takes `today` (permits, gauges, dates of materials).

## Build
1. **At the gate.** Sign-off and issue also run the checks now, read only (`engine.evaluate` on the command's connection, no event), and refuse
   with the existing `MSG_NOT_READY` when the fresh answer is not ready, under the same unknown-check setting. The stored row must still
   say ready: never more permissive than today. The refusal rolls back, so nothing is written; name no check in the text.
   If a check is bounded by time, the bound of the engine stands. State the cost in statements and ms in the report.
2. **The day turns.** The follower (`tl awp worker`) asks for an evaluation of the IWPs in Constraint check and Ready of a project once per
   site day (`sitetime.site_day`), bounded and in turn like the first sweep of a new follower, and restart-safe with what exists
   (the stored evaluation's `today` against the site day: no new table, no schema change). An IWP already evaluated for the day is not
   asked again. A list then stops showing ready within one poll of the site's midnight.
3. `engine.now_date` is the UTC day: the job evaluates for the later of that day and the site day of the IWP. Stored `today` stays a day.
4. The scaffold case end to end is the acceptance: ready on the due day; one site day later, no event in between: issue refused; after one
   worker poll and job the IWP is back in Constraint check; a new inspection makes it ready again.

## Allowed
`packages/tl-modules/awp/src/tl_mod_awp/{handlers/signoff.py,readiness/**}`, `packages/tl-cli/src/tl_cli/awp_run.py`, tests of awp and of the CLI
worker, testkit worlds only to fix a clock, the report `docs/reports/P2-SITEFORMS/S16.md`.
Not: schema, events, settings, access words, baselines, the permission snapshot, the viewers. If a rule needs one of these: stop, return it.

## Tests (fixed clocks, both adapters)
The acceptance; Perth and Toronto either side of midnight; stored not ready but fresh ready is refused; a check that raises follows the unknown
setting; a restart does not ask twice in one day; the cap holds over more IWPs than one batch; rebuild equal; no hidden name in the refusal.
Existing sign-off tests that wrote a ready row by hand: give their world real passing checks or the registry seam, never weaken an assertion.
Mutants: sentinel; drop the fresh evaluation at issue; same at sign-off; day compare reversed; site day -> UTC day.
Gate: `just check`; `just gate` on awp, scaffold, permits, tl-cli worker tests and the pin list of S14d's report; `just gate-pg` on awp.
