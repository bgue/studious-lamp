# ADR-0051 — Route amendments for quality: other subjects, subtype, module sign words, ready blockers, the hop rules

Status: proposed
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
   type no module declares. Why: route must not import quality; the reader keeps `when` evaluated once at creation.
2. **`applies_to.subtype` is turned on** (listed in ADR-0040 d4). It matches the subject's declared subtype field
   (`issue_type` for issues). A route names either `commodity` or `subtype`, not both.
3. **`sign` is turned on for module words only.** A step's `sign` may name an existing word of
   `schema/settings/access-words.yaml` owned by the module of the route's subject type and of table word
   `controller`. Confirming (and refusing) that step needs `route.step.confirm` **and** the sign word. Fine
   `route.sign.*` words stay refused until row 9. Why: the route, not code, says who may sign each issue step.
4. **Ready blockers.** A module may register, per subject type, a pure read that returns step keys not ready with a
   fixed reason (`ReadyBlocker`, an entry point group read by `route`). `effective_states` and `ConfirmStep` both
   apply it. Quality registers one: an issue's `close` step is blocked while an issue linked by `addresses` or
   `escalated_from` is open. Why: closure guards stay data-light and visible on every surface that shows readiness.
5. **Gate inspection subject.** The inspection a gate step plans names the traveler as subject when the traveler's
   subject names no subject, and the traveler's subject otherwise (an issue traveler: the issue). The traveler keeps
   the inspection in `gate_inspections`. Why: inspection, issue, root is two hops; inspection, traveler, issue, root
   would be three.
6. **No assignment line on a traveler whose subject names a subject.** `OfferAssignment` refuses such a line (fixed
   text) until the confidentiality engine follows more hops (ADR-0041 option C). Why: assignment, traveler, issue,
   root is three hops.
7. **Evidence subject.** `RecordStep` refuses a form submission whose subject is neither the traveler nor the
   traveler's subject.
8. **Commands turned on now:** `WaiveStep` (`route.step.waive`, reason; refused in Strict), `AddStep` (an extra
   attempt of an existing step or a step of the pinned route version, with a cause reference; `route.step.confirm`),
   `VoidTraveler` (new word `route.traveler.void`, controller; Void is already a traveler state). All acts, online
   only, never proposable, `delegation: excluded:reserved`.
9. **ITP read.** `itp_of(route)` is a pure function of the route package (no ledger): one row per step with an
   `inspection` key. It is part of the route package reader, so any surface may show it without a subject.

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
