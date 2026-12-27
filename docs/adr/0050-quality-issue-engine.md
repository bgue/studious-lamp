# ADR-0050 — Quality Issue engine: one record for NCR, CAR, QSR, punch, deficiency and calibration findings, its states from a Route

Status: accepted (owner defaults, 2026-12-20)
Date: 2026-12-19
Deciders: quality design session (drafts); the owner decides (schema, access words, confidentiality rows, numbering)
Brief sections: §9 M5, §10.5, §12, §25.5 (human gates); ADR-0016, ADR-0034, ADR-0040, ADR-0041

## Context
Roadmap row 5 asks for an Issue engine with NCR, CAR and QSR, then inspections, deficiencies and calibration, with ITPs
and checklists as generated views of a Route, and the existing punch list as one Issue type. ADR-0040 decided that step
lists live in Routes, not in hand-written state lists, and withdrew row 5's ITP template. The Phase 3 plan (I1, I2) and
`module-designs/quality.md` still list a hand-written state list per record (NCR, CAR, QSR, Deficiency, ITP). The
hidden-record statement has about 347 bytes of headroom and each `SUBJECT_LINKS` row costs about 900 (ADR-0041). The
design is `docs/build-spec/module-designs/quality-issue-engine.md`; the build plan `docs/tickets/P2-QUAL/README.md`.

## Decision
Build one record type `quality.Issue` with a closed `issue_type` (ncr, car, qsr, punch, deficiency, calibration) and
run each issue's life on a `route.Traveler` whose subject is the issue, with one route per type in a company package.
Store on each issue the root record that governs its visibility. Fold the punch item into the type `punch` in place.

1. **Issue record, register fields only.** `quality.Issue` holds type, subject (root), about, from-issue and link kind,
   severity, category, area, system, owner (person or party reference), due date, impact fields and `traveler_id`.
   `status` (Open, Closed, Void), `stage` and `closed_on` are projection columns, never typed by a command.
   Why: the register and completions need fast columns; the work and its sign-offs belong to the traveler.
   Consequence: new record type, events `Issue.Raised`, `Issue.Edited`, `Issue.ImpactSet`, `Issue.Voided`,
   projection `cur_quality_issue`, numbering `NCR CAR QSR PUN DEF CAL` (human gates).
2. **States from a Route.** `RaiseIssue` creates the issue and, in the same unit, a traveler on the route the
   project's pins adopt for its type (`issue-ncr`, `issue-car`, `issue-qsr`, `issue-punch`, `issue-deficiency`,
   `issue-calibration` in `co.acme.quality-routes@1.0.0`). Facts, acts, evidence, holds and the doer rule are the
   route engine's (ADR-0040 d12, d23). The quality projector derives `stage` (first step in file order not confirmed
   or waived) and `status` (Closed when the traveler is Complete) from the traveler's events.
   Why: one step engine; ITPs, punch and NCR closure read the same events.
   Consequence: the route engine takes subjects other than scope items (ADR-0051).
3. **Links and closure.** A CAR addresses an NCR (`addresses`); a deficiency or punch escalates to an NCR
   (`escalated_from`). The `close` step of an issue is not ready while a linked issue is open (a ready blocker, ADR-0051
   d4). `LinkAffected` adds `affects` links, each record checked visible, all or nothing.
4. **Root subject.** `subject_id` is the root of the chain of the record the issue is raised against, read as the
   actor: at most two steps up, and the raise is refused when the record reached still names a subject, when the
   record is of an `ALSO_SUBJECT_LINKS` type (model scope, viewpoint) or of an `OWN_CLASS_TYPES` type (form
   submission). CAR and escalated NCR copy the root of the issue they come from. `EditIssue` never changes
   `subject_id`, `about_id`, `from_issue_id` or `issue_type`. Links are shown per viewer. An issue has no class of its
   own. One `SUBJECT_LINKS` row `("quality.Issue", "cur_quality_issue", "id", "subject_id")` replaces the PunchItem
   row. Why: the traveler (two hops), its gate inspections (named on the root, one hop) and evidence forms (named on
   the issue, two hops) stay within `_HOPS = 2`; a third hop would let a classless record govern and leak.
   Consequence: ADR-0041 HSQL-S1 merges first; the two rows swap in one merge to trunk; a depth test over every type
   that hangs on an issue (security row Q9).
5. **Punch item folded in place (ADR-0034).** `quality.PunchItem`, its six events, its workflow file, its table, its
   `SUBJECT_LINKS` row and its six words are removed. Keys `PUN`, the `tl punch` verbs, the `/punch` read routes and
   body shapes, the MCP read tools, the terminal log and the `d` key keep their names and call the engine; the punch
   commands keep their names as type-fixed wrappers. `propose_punch_item` becomes `propose_issue` with a type. The
   fold is staged in four pieces (quality engine swap; terminal; API and MCP; models, qr and testkit) on a staging
   branch that merges whole.
6. **Words.** New: `quality.issue.raise` (user), `quality.issue.edit` (user), `quality.issue.impact` (controller),
   `quality.issue.void` (controller), `quality.issue.close` (controller, a step sign word), `quality.ncr.disposition`
   (controller, a step sign word), `quality.instrument.edit` (user), `quality.instrument.calibrate` (controller: a
   calibration clears the hard block), `quality.instrument.fail` (controller). Retired: `quality.punch.raise`,
   `.edit`, `.clear`, `.verify`, `.reopen`, `.void`. Step facts and acts use the route words; the traveler create and
   void inside `RaiseIssue` and `VoidIssue` are internal and need only the quality word (ADR-0051 d10); only `sign`
   steps need two words.
7. **Agents.** `RaiseIssue` is proposable (`propose_issue`) and marked `delegation: eligible`; every other new command
   is `excluded:reserved`, `SetIssueImpact` `excluded:money`. No agent tool confirms, dispositions, closes, waives,
   voids or fails a calibration (ADR-0040 d17).
8. **Instruments and calibration.** `quality.Instrument` (key `INST`, its own subject, offline `none`) with events
   Registered, Edited, Calibrated (fact), CalibrationFailed (act, raises a `calibration` issue in the same unit),
   Retired. `Inspection.ResultRecorded` gains `instrument_ids`; `quality.calibration.block_mode` (`hard` default)
   refuses a past-due or failed instrument. Due and Overdue are computed on read with a passed-in date.
9. **Inspection reject raises a deficiency**, not a punch item (owner question OQ2 of the design; default yes).
10. **Impacts are hooks, not money.** Cost estimate, cost code, schedule days and activity reference are fields read
   by `issue_impacts` and shown as candidate constraints; nothing is written into cost or schedule. They are shown
   only to holders of `quality.issue.impact` and are absent from exports, reports, MCP tools, agent reads and feed
   cards (a walk row proves it).

Amendment (P2-QUAL U1a, 2026-12-27): the projected column of decision 1 is `issue_status`; the payload and the texts say
"status".

## Consequences
- Contracts changed: record types `quality.Issue`, `quality.Instrument` (new), `quality.PunchItem` (removed); events of
  decisions 1, 5, 8; projections `cur_quality_issue`, `cur_quality_instrument`, `cur_quality_inspection_instrument`;
  access words of decision 6; `SUBJECT_LINKS` +1 then -1; MCP tool rename; route package `co.acme.quality-routes`.
- Tickets re-issued: Phase 3 I1 and I2 as written are withdrawn (`09-phase3-plan.md`); `quality.md` records and states
  are superseded by the design file; P2-INSP demo clause 2 text changes (deficiency).
- Gates affected (owner, each an APPROVALS line): this ADR; schema merge of the quality reshape; record types and
  numbering patterns; access words added and retired; the confidentiality row and the depth test (Q9); the route
  package publish; the setting `quality.calibration.block_mode`; the MCP allow lines of `propose_issue` and the read
  tools; the security review per wave and at DONE. The approver of each is the owner.

## Alternatives considered
| Option | Why not |
|---|---|
| A record type per issue kind, each with its own workflow file | Six state lists by hand; ADR-0040 d2 and d3 keep steps in routes |
| Issue steps as events on the issue's own stream (no traveler) | A second step engine beside the route; the doer set, evidence checks and holds would be copied |
| Keep `quality.PunchItem` beside the engine | Two punch lists; no legacy is needed before first deployment (ADR-0034) |
| Issue subject = the record it is raised against | Chains of three hops through travelers and inspections; leaks under `_HOPS = 2` |
| An own confidentiality class per issue | A new source row and statement bytes; wait for ADR-0041 option C |
