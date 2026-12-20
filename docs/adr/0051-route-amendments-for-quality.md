# ADR-0051 — Route amendments for quality: other subjects, subtype, module sign words, ready blockers, the hop rules

Status: accepted (owner defaults, 2026-12-20)
Date: 2026-12-19
Deciders: quality design session (drafts); the owner decides (route format freeze, route module interface, confidentiality)
Brief sections: §5.2, §25.5; ADR-0040 (amended here), ADR-0016, ADR-0041, ADR-0050

## Context
ADR-0050 runs the life of every quality issue on a `route.Traveler`. RT-1 built the traveler for one subject type
(`awp.ScopeItem`, `handlers/create.py` `load_record(..., (SCOPE_ITEM,))`), a route format whose `applies_to` has
`record_type` and `commodity` only (`tl_schema/packages.py` `RouteAppliesTo`), the `sign` key in `UNBUILT_KEYS`, and
step readiness from order, gates, constraints and holds only. ADR-0040 decision 4 freezes the format at its merge and
says a key past its list is a new ADR. This ADR states the changes quality needs and nothing else.

## Decision
Amend ADR-0040 as follows.

1. **Subject types are a registry.** A module declares the record types a traveler may follow and a pure reader of
   the subject's `when` values (`ModuleSpec` entry, read by `route`): `awp.ScopeItem` (the RT-1 reader) and
   `quality.Issue` (its fields `issue_type`, `severity`, `category`, `area`, `system`). `CreateTraveler` refuses a
   type no module declares, and a subject that is itself a traveler. Why: route must not import quality; the reader
   keeps `when` evaluated once at creation. Built in piece U0 of P2-QUAL, merged first; the technical register
   consumes it and declares its item types only (an item, never a traveler, may be the subject of a traveler or of
   an issue: an issue on a traveler would stop the chain at a classless record).
2. **`applies_to.subtype` is turned on** (listed in ADR-0040 d4; piece U0). It matches the subject's declared subtype field
   (`issue_type` for issues). A route names either `commodity` or `subtype`, not both.
3. **`sign` is turned on for module words only.** A step's `sign` may name an existing word of
   `schema/settings/access-words.yaml` owned by the module of the route's subject type and of table word
   `controller`. Confirming (and refusing) that step needs `route.step.confirm` **and** the sign word. Fine
   `route.sign.*` words stay refused until row 9, and so does any `sign` on a route whose subject is an
   `awp.ScopeItem` (no awp word qualifies). Why: the route, not code, says who may sign each issue step.
4. **Ready blockers.** A module may register, per subject type, a pure read that returns step keys not ready with a
   fixed reason (`ReadyBlocker`, an entry point group read by `route`). `effective_states` and `ConfirmStep` both
   apply it. A list read calls it once for all travelers on the page (RT-1 D24), never per row. Quality registers
   one: an issue's `close` step is blocked while an issue linked by `addresses` or `escalated_from` is open. Why:
   closure guards stay data-light and visible on every surface that shows readiness.
5. **Gate inspection subject.** The inspection a gate step plans names the traveler as subject when the traveler's
   subject names no subject (scope items, unchanged), and otherwise the **root** of the traveler's subject (an issue
   traveler: the issue's root). The traveler keeps the inspection in `gate_inspections`. Why: inspection, root is
   one hop, and a code on that inspection is two; naming the issue would make a code three.
6. **No assignment line and no scan code on a traveler whose subject names a subject.** `OfferAssignment` refuses
   such a line and `qr.issue` refuses such a traveler (fixed texts) until the confidentiality engine follows more hops
   (ADR-0041 option C). Why: assignment or code, traveler, issue, root is three hops.
7. **Evidence subject.** On a traveler whose subject names a subject, `RecordStep` refuses a form submission whose
   subject is not the traveler's subject (the issue). Scope-item travelers keep the RT-1 rule. Why: submission,
   traveler, issue, root would be three hops.
8. **Commands turned on now:** `WaiveStep` (`route.step.waive`, reason; refused in Strict), `AddStep` (an extra
   attempt of an existing step or a step of the pinned route version, with a cause reference; `route.step.confirm`),
   `VoidTraveler` (new word `route.traveler.void`, controller; Void is already a traveler state). All acts, online
   only, never proposable, `delegation: excluded:reserved`.
9. **ITP read.** `itp_of(route)` is a pure function of the route package (no ledger): one row per step with an
   `inspection` key. It is part of the route package reader, so any surface may show it without a subject.

10. **Internal acts for issue travelers.** `RaiseIssue` creates its traveler and plans its gate inspections, and
   `VoidIssue` voids its traveler, as internal parts of the quality command, checked against the quality word only
   (not `route.traveler.create`, `quality.inspection.plan` or `route.traveler.void`). Route commands sent directly
   cannot create or void a traveler whose subject is an issue. Only a `sign` step needs two words (d3).

Additive versus changed: d1, d2, d4, d8, d9 and d10 add to the RT-1 engine and leave scope-item travelers as they
are. d3 turns on a key RT-1 refuses, and d5 to d7 change RT-1 rules (`create.py` loads only `SCOPE_ITEM`;
`RouteAppliesTo` has no `subtype`), but only for travelers whose subject names a subject. A pin test proves the RT-1
route hashes, the `co.acme.routes@1.0.0` fixture and the RT-1 traveler fixtures are unchanged.

## Consequences
- Contracts changed: route format (`subtype`, `sign` built); `ModuleSpec` or entry-point groups for traveler subjects
  and ready blockers; route commands `WaiveStep`, `AddStep`, `VoidTraveler`; events `Step.Waived`, `Step.Added`,
  `Traveler.Voided`; word `route.traveler.void`; the inspection subject rule in `create.py`; the assignment refusal.
- Tickets re-issued: none of RT-1; RT-2a and RT-3 inherit decisions 1, 4 and 8 instead of building them.
- Gates affected (owner, APPROVALS lines): this ADR; the route format change (schema-package gate); the route module
  interface (core interface review); confidentiality rules 5 to 7 (security review with walk rows); the new word.

## Alternatives considered
| Option | Why not |
|---|---|
| A new route key `requires_closed` for closure guards | Generic link semantics in the route format; a blocker is one module's rule |
| Fine `route.sign.<pack>.<kind>` words now | Needs the row 9 grant model; module words already exist in the role table |
| Raise `_HOPS` to 3 | n-squared statement growth over a cap with 347 bytes spare (ADR-0041) |
| Run issue step acts through quality-only commands with quality words | Two doors to one step; the doer rule and evidence checks would be duplicated |
