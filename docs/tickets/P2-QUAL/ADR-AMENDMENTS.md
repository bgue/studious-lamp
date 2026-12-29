# Proposed amendment lines for ADR-0050 and ADR-0051 (P2-QUAL re-plan r2). Not applied: the owner accepts, then the ADRs gain them.

## ADR-0050, new section "Amendments (2026-12-27, P2-QUAL r2)"
- d1, d3 (links): `from_issue_id` and `link_kind` are not built. A CAR or an escalated NCR is raised with `about_id` = the issue it comes from; the root is copied
  by the root rule. There is no `addresses` or `escalated_from` relation: the `raised_against` link says it. An issue's `close` step waits while an issue of
  type `car` or `ncr` whose `about_id` is this issue is Open; it is released by Closed or Void. `LinkAffected` comes later. One NCR for each disposition.
- d5 (timing): the punch item is not folded in this increment. `quality.PunchItem` stays its own record, and `punch` is not a type that can be raised. The fold is
  decided after the owner's viewer work.
- d10 (impact): no impact field, `Issue.ImpactSet`, `SetIssueImpact` or word `quality.issue.impact` in this increment (a word cannot hide a field: record history
  has a class filter only). Impact returns as a record of its own with its own class.
- d2 (routes): the first package carries `issue-ncr` and `issue-car` only, with plain steps; `disposition` and `client-concurrence` are gates.
- d7 (agents): `RaiseIssue` ships `excluded:reserved`; it becomes `eligible` with `propose_issue`.

## ADR-0051, new section "Amendments (2026-12-27, P2-QUAL r2)"
- d10 and alternative row 4 (step commands on the issue): a person acts on an issue step through quality commands on the issue (`RecordIssueStep`, `SignIssueStep`,
  `RefuseIssueStep`, `ReopenIssueStep`, `WaiveIssueStep`, `VoidIssue`) that call the route engine. The route word is checked inside the handler; the doer rule and
  evidence checks stay in one place. This replaces the rejected alternative "Run issue step acts through quality-only commands with quality words".
- d3 (sign): `sign` is one word, a controller word of the subject's module, refused on any `awp.ScopeItem` route (although `awp.iwp.signoff` is a controller word) and
  beside `inspection`. Confirm and refuse need `route.step.confirm` and the word.
- d8 with d3 (waive and add): waiving or adding a signed step needs its sign word; a waive is refused while the step's blocker holds. A waived step earns no credit;
  a void leaves the gate inspections.
- d4 (blockers): a field `TravelerSubject.blockers` (one call for all subjects of a list), not an entry-point group. The text is fixed: no id, key or count.
- d6 (assignment, scan code): refused for every traveler of a `quality.Issue`, with or without a subject.
- d1: `quality.Issue` is the one traveler subject type that may hide through another record.
- New (gate steps): a gate step follows the newest reinspection of its inspection; an accepted and verified one is final (piece G1).
- New (the ordered traveler, SR2a): `TravelerSubject.ordered` (default false; `quality.Issue` sets it). The steps of an ordered traveler are confirmed and waived in order: each included step before the step is Confirmed or
  Waived, signed or not. A step is also not confirmed when a step before it was recorded after this step's newest fact of the open attempt (order is the traveler's own version, never a clock); it is refused and
  recorded again. A refusal is free of both rules, a waiver of the step is free of the second. Scope items and register items are not ordered. A step passed by the verification of its inspection follows neither rule (Q25, open; no shipped quality route has one). A reopened step leaves later confirmations standing (Q21, open).
