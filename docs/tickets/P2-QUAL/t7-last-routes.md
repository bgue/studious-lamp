# t7: routes `issue-qsr` and `issue-deficiency`   kind: ticket   review: full

Base `p2/register-u4b`. Branch `p2/register-t7`. Written by the orchestrator (package content, one seed line, tests); reviewed in a fresh context.

## Goal
Every kind of issue a person can raise has a route. `tl quality raise` of a surveillance report or a deficiency answered "no route is in force".

## What
- New `schema/fixtures/packages/co.acme.quality-routes@1.2.0.yaml`: 1.1.0 with two routes and three forms added, nothing else changed but header, `version` and `description`. 1.0.0 and 1.1.0 are not touched.
- `issue-qsr` (design table 3.2): `issue` (form `qsr-report`), `response` (form `qsr-response`), `accept` and `close` (both `sign: quality.issue.close`), in that order.
- `issue-deficiency`: `fix` (form `deficiency-fix`), `verify` after it. `verify` names no `sign` (design 3.5): a holder of `route.step.confirm` confirms it, never the person who recorded that same step.
- The demo project's seed puts 1.2.0 in force. The demo `P2-QUAL` keeps publishing 1.0.0 on its own ledger. A project on an earlier edition adopts 1.2.0 itself.

## Not here
A failed inspection question still raises a punch item, not a deficiency (owner question OQ2). `issue-punch` waits for the punch fold (D6).

## Tests
`test_issue_shipped_routes.py` (both routes walked to Closed; the doer may not confirm), `test_quality_routes_publish.py` (publishes; adds only its routes; every raisable kind has a route), `tests/tools/test_demo_project_quality.py`.

## Owner gate (PENDING)
Publish of `co.acme.quality-routes@1.2.0`, with two things the engine allows on `issue-deficiency` (review F2, F3; STATE Q23, Q24):
- the person who recorded the fix may confirm the check, when another person recorded the check and a third confirmed the fix;
- one controller may waive both steps, each with a reason, and so close a deficiency alone.
