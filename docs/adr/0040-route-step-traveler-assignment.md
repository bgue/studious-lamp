# ADR-0040 — Route, Step, Traveler and Assignment: one record of field work, versioned routes, and assigning ready steps

Status: accepted (owner, 2026-12-15)
Date: 2026-12-13
Deciders: orchestrator session (design lead); the owner accepted the recommendations of the two memos on 2026-12-13
(`docs/build-spec/roadmap-2026-12-10.md`, "Owner answers, 2026-12-13"). The owner accepted this ADR on
2026-12-15, with the recommended defaults for the open questions below.
Brief sections: §5.2 (events), §5.4 (generated current state), §9 (M9 requisitions), §18.10 (bulk export), §22
(offline), §25.5 (human gates)

## Context
Roadmap row 4 asked the workflow engine to hold "the steps a form or a text message may take"; row 5 planned ITPs and
checklists as their own templates; row 6 planned hand-written state lists per discipline; AWP rules of credit already
hold step names with weights and no order, evidence or signer. That is three copies of one step list. The memos
`docs/build-spec/specs/route-memo.md` and `docs/build-spec/specs/dispatch-memo.md` proposed one concept for the work
itself (Route, Step, Traveler) and one record for who is sent (Assignment). The owner accepted every recommendation
on 2026-12-13. This ADR fixes the data shape, the rules and the boundaries before any build; the build plan is
`docs/build-spec/specs/route-assignment.md`.

Checked in the tree at `51ba75064` (the memos' "built" claims that this ADR relies on):

| Part | State |
|---|---|
| Workflow engine (`tl_core/workflow/`, files in `schema/fixtures/workflows/`): one current state per record, guards incl. `no_open_blocking_constraints` | Built |
| Forms engine contract (`tl_core/forms/`), module `forms`; ADR-0031 decision 10 (fact late, act refused) | Built; the delivery route `POST /forms/deliveries` and the phone outbox are **not** built (Phase 3, SF-CREATE) |
| Offline classes and `capture_allowed` (`tl_core/offline.py`): `controller`, `admin`, `company` words are central and never queued | Built, not wired to a phone |
| `quality.Inspection` with point kinds hold, witness, review, surveillance; `quality.Checklist` | Built |
| `tl:valid_time` tags on quality events (ADR-0026 decision 2) | Built |
| `requisitions.WorkOrder` (Open, Scheduled, In progress, Done, Closed, Cancelled; `assigned_to` free text) | Built |
| `awp.WeeklyPlan` and `awp.WeekCommitment` (`foreman` actor text, outcome done or missed, PPC); `awp.IwpProgress` from rules-of-credit editions in schema packages (`co.acme.awp@1.1.0`) | Built |
| `awp` CWP `assigned_party` free text; `correspondence.Party` | Built |
| Crew record, external party accounts, channel contract (`tl_core/channels/`) | **Not built** (ADR-0035 to 0039 proposed) |
| Agents never accept a proposal (`tl_core/services/proposals.py`); delegation policies (ADR-0029) | Accept rule built; delegation accepted, not built |

## Decision
Build one module `route` for Route definitions and Travelers, and one module `assign` for the Assignment. A Route is
a versioned file of Steps in a partial order; a Traveler is a record that follows one subject and carries that
route's steps configured at creation; step outcomes are immutable events, either attested facts or acts; an
Assignment gives ready steps (or a plain line of work) to a person, crew or party for a window and a place, and
credit follows confirmation by someone other than the doer. The decisions below are numbered; each says what, why,
and the consequence. The revision of 2026-12-13 answers the plan check under `## Plan check` in the spec; decisions
6, 9, 11, 12, 16, 17, 18, 20, 22, 23, 24, 25, 26 and 27 changed and say so at their end.

### A. Words and boundaries

1. **The words are Route, Step, Traveler and Assignment.**
   What: "Route" is the definition, "Step" one operation in it, "Traveler" the live instance on one subject,
   "Assignment" the record of who is sent. "Work order" stays with requisitions until the fold-in (decision 24)
   removes the record; "dispatch" stays with thread commands (ADR-0018); field work says "assign". The older
   "routing" of correspondence domains and agent requests (ADR-0028) is renamed **message-routing** before first
   deployment; the inventory is in the spec, and no rename happens in this ADR.
   Why: three existing words clash with manufacturing usage; nothing is deployed, so the clash is cheap to remove now.
   Consequence: user-facing text, CLI groups (`tl route`, `tl traveler`, `tl assign`) and access words use these words
   only.

2. **The Route replaces the configurable workflow of roadmap row 4.**
   What: the per-record-type, admin-configurable state machine (extension plan X5b) is not built for steps. The
   workflow engine stays as record status: it holds the Traveler's and the Assignment's status, not the steps.
   Why: a state machine has one current state; work has parallel, repeated and reworked steps.
   Consequence: row 4's "workflow engine slice" is dropped; its effort moves to RT-1.

3. **ITPs and rules of credit become generated views of routes.**
   What: an ITP is the list of a route version's inspection steps (point kind, party, checklist, signer), rendered
   read-only. A rules-of-credit edition for a commodity is the route's credit column. The manual rules of credit
   stay as the fallback for scope with no route.
   Why: one step list, never typed twice.
   Consequence: row 5 builds no ITP template; RT-3 adds ITP generation and a generated rules-of-credit edition.

### B. The Route (definition)

4. **A Route is a versioned, immutable file in a schema package, not a ledger record.**
   What: a route file lives in a package (`co.acme.routes@1.0.0`), loaded and checked like workflow definitions;
   a published version never changes and has a content hash; company default with project override by the
   existing package adoption pins. Fields: `id`, `version`, `title`, `applies_to` (a record type and an optional
   subtype or commodity), `dial` (decision 8), `steps`.
   Why: it is configuration, reviewed like schema, and in-flight travelers must finish on the version they started.
   Consequence: publishing a route is a schema-package change under the package workbench rules; the format is
   frozen at its merge, and a key past the list below is a new ADR.

5. **Steps form a partial order.**
   What: each step has a `key`, a `name`, a plain `instruction`, and `after`: empty (any order, the default), a list
   of step keys, or `gate: true` (after every earlier step in the file). The order is checked acyclic at publish.
   Why: site work is "three in any order, then a hold"; a straight line is wrong by default.
   Consequence: readiness (decision 11) reads the order; the dial decides how hard it is enforced.

6. **Per-step requirements are a closed list of optional keys.**
   What: `when` (a condition, decision 7); `quantity` (counts by quantity, with a unit); `evidence` (a form template
   id and version, a minimum photo count, a reading); `inspection` (point kind, checklist id, attending party role);
   `material` (item class, lot required yes or no); `labour` (trade, qualification code); `tools` (calibration
   required); `documents` (current revision required); `sign` (decision 21); `credit` (weight, by quantity or not);
   `on_reject` (the repair steps offered when its inspection is rejected); `dial` (a per-step override that may only
   be stricter).
   Why: what a step demands must be data, checked by the server, never trusted from a client.
   Consequence: the grammar of every key is frozen at the format merge, but publish **refuses** a route that uses a
   key whose increment is not built, as it refuses fine words (decision 21); a key accepted and not enforced would
   give false assurance. RT-1 turns on `after`, `gate`, `when`, `evidence`, `inspection`, `credit`, `quantity`; each
   later increment turns on the keys it names (spec, increments). **Changed 2026-12-13 (plan check F12):** was
   "accepted by the format and enforced later".

7. **Conditions use the forms grammar and are evaluated once, at traveler creation.**
   What: `when` is the closed grammar of ADR-0031 decision 3 (comparisons joined by `all`, `any`, `not`, at most 3
   deep), over the subject's fields and pset values. The traveler records the route id, version, hash, the input
   values used and the resulting step list with the reason for each excluded step.
   Why: "why does this weld have heat treatment" must be answerable later without re-running anything.
   Consequence: a change in the subject's properties or a new route version never changes a traveler silently; it
   is a reconfiguration act (decision 15).

8. **One flexibility dial, three positions, one record type.**
   What: `guide` (any order, evidence optional, anyone on the team, skip with a one-line reason), `controlled` (free
   between gates, gates are hard stops, required evidence where stated, named words on sign-off steps, skip needs a
   waiver), `strict` (every stated predecessor enforced, evidence with lot and operator on every step, no skip; a
   deviation is its own approved record). The dial changes what is demanded, never the record type or its events.
   Why: a checklist and a fab-shop traveler are the same thing at different strictness.
   Consequence: moving a route from Controlled to Strict is a new route version; nothing converts.

### C. The Traveler (instance)

9. **A Traveler is a record `route.Traveler` with one subject.**
   What: key allocated (`P123-TRV-0001`); exactly one subject record (an AWP scope item in RT-1, a technical item
   from row 6); pinned route id, version and hash; the configuration of decision 7; optional schedule activity
   reference; a **location** (work area or location reference). No current holder: who is doing what belongs to
   assignments. Record status by the workflow engine: Open, In progress, Complete, Closed, Void; the move Open to In
   progress (taken by the first recorded step) carries the guard `no_open_blocking_constraints` phase `start`.
   Offline class `draft_only`.
   Why: the traveler is the history of the thing, not of the dispatching; ADR-0024 refuses a constraint whose phase
   no guard of the subject's workflow names (`constraints/errors.py:29`), so without a `start` guard no constraint
   could be raised on a traveler.
   Consequence: new record type (human gate); subject rows in `tl_core/confidentiality.py` (decision 27); the route
   projector consumes Constraint events for readiness (decision 11). **Changed 2026-12-13 (plan check F8):** the
   In progress state and its `start` guard are new.

10. **Step states are a projection, never a status column.**
    What: one row per traveler, step key and attempt: `not_ready`, `ready`, `done` (a fact recorded, awaiting
    confirmation), `confirmed`, `held`, `failed`, `waived`, `void`. Rebuilt from the traveler's events and the
    linked inspections' events.
    Why: several steps are open at once; a step may run more than once.
    Consequence: `cur_route_traveler_step` is generated DDL and rebuildable (AGENTS.md rule 4).

11. **Ready is computed from order, gates, constraints and holds.**
    What: a step is `ready` when its `after` steps are `done` or `confirmed` (Guide shows the order without
    enforcing it), every earlier gate's linked hold inspection is accepted and verified, the traveler has no open
    blocking constraint of phase `start` (ADR-0024), and the step is not void or waived.
    The gate's inspection is created and linked when the traveler is created (the gate step is configured), in the
    same unit of work, and only if the actor also holds `quality.inspection.plan`; without it the create is refused.
    Why: on site "next in order" and "ready" differ; constraints already say why work cannot start; readiness needs
    the linked inspection to exist, and `route.traveler.create` must not become a way round the inspection plan word.
    Consequence: a blocked step is an open constraint, not a broken route. **Changed 2026-12-13 (plan check F9):**
    the create-and-link and the plan-word check are new.

12. **Step events, and which are facts and which are acts (ADR-0031 decision 10).**

    | Event | Kind | Who | Notes |
    |---|---|---|---|
    | `Traveler.Created` | act | `route.traveler.create` (user) | route pin, inputs, step list |
    | `Step.Recorded` | **fact** | `route.step.record` (user), the doer | step, attempt, `done_at` (`tl:valid_time`), quantity, evidence refs (form submission, files, lots), assignment id; **`recorded_by`** (the session account, stamped by the server) and **`proposal`** (proposal id and proposer, when an accepted proposal wrote it) |
    | `Step.Confirmed` | act | `assign.confirm` or `route.step.confirm` (controller), never the doer | carries `expected_version` |
    | `Step.ConfirmRefused` | act | as above | back to `ready` with a reason |
    | `Step.Held` | tightening act | `route.step.hold` (user) | stops the step; online only until the ADR-0031 amendment (decision 16) |
    | `Step.HoldLifted` | act | `route.step.confirm` (controller) | never queued |
    | `Step.Waived` | act | `route.step.waive` (controller) | reason; refused in Strict |
    | `Step.Added`, `Step.Voided` | act | `route.step.confirm` | cause ref: an inspection reject, an NCR, a document revision |
    | `Traveler.Reconfigured` | act | `route.traveler.create` | new route version or inputs; the added and voided steps with reasons |
    | `Traveler.LocationSet` | fact | `route.step.record` | |

    A hold or witness point is not a traveler event: it is the linked `quality.Inspection`, and its result and
    verify are the inspection's own acts. Two `Step.Recorded` facts for one attempt do not conflict: the first
    counts, the next is corroboration, and a disagreement (quantity, lot) is kept and flagged for a controller.
    Why: facts tighten and merge; acts change what is permitted and must see the current state. The envelope `actor`
    is outside the event hash (`ledger/hashing.py`, ADR-0026 finding b) and an accepted proposal records the
    accepting person as actor, so the doer check (decision 23) reads `recorded_by` and `proposal` from the payload.
    Consequence: the event catalog gains these types under the `route` module (schema gate). RT-1 builds
    `Traveler.Created`, `Step.Recorded`, `Step.Confirmed`, `Step.ConfirmRefused`, `Step.Held`, `Step.HoldLifted`;
    waive, add, void, reconfigure and location follow (spec). **Changed 2026-12-13 (plan check F5, F11, F3):** the
    payload stamp, the hold staying online and the RT-1 subset are new.

13. **Rework adds steps; nothing is erased.**
    What: a rejected inspection marks its step `failed`; the step's `on_reject` list is offered as `Step.Added`
    (repair, re-inspect), linked to the reject and to any NCR. The failed attempt stays in history.
    Why: construction repairs in place and must keep the failed attempt.
    Consequence: repair rate and first-pass yield are counts over events.

14. **Late entry is bitemporal.**
    What: `done_at` is world time, tagged `tl:valid_time`; the ledger's `recorded_at` is entry time. A fact is
    accepted late with its own time inside `forms.late_accept_hours`; an act whose target moved is refused. The
    device clock is a claim: recorded, never used to make work more permitted (ADR-0031 decision 17: receipt time
    governs first).
    Why: Tuesday's work entered on Thursday must read as both.
    Consequence: credit by period uses world time of the confirmed fact; audit uses ledger time.

15. **A design change reconfigures, it does not rewrite.** A new route version or changed subject properties is a
    `Traveler.Reconfigured` act that adds and voids steps with a visible reason; done and confirmed steps stay.
    Consequence: a drawing revision produces a reviewable delta, proposed by an agent or a person (decision 17).

16. **Offline outbox payloads are facts only.**
    What: the queued commands are `RecordStep`, `SetTravelerLocation` and `HoldStep`, each with the idempotency key,
    traveler id, step key, attempt, `done_at` claim, quantity, form answers against the pinned template, upload ids
    and lot refs, and no `expected_version`. Confirm, waive, lift, reconfigure and every assignment confirm are
    online only (controller words are central in `capture_allowed`).
    Why: facts are small and tightening; acts must see the target.
    Consequence: the payloads ride the phone outbox when SF-CREATE builds it; RT-1 records online only. `HoldStep`
    is a queued tightening act, and ADR-0031 decision 14 keeps `TIGHTENING_COMMANDS` a closed list (owner decision
    4): queueing it needs an **ADR-0031 amendment**, a human gate, deferred until the outbox is built. Until then
    `HoldStep` is online only. **Changed 2026-12-13 (plan check F11):** the amendment gate is new.

### D. Agents, text, schedule, credit, sign-off

17. **Agents draft; they never sign, confirm, waive or lift.**
    What: agents may propose `CreateTraveler`, `RecordStep` (from a photo or a text), `AddStep` from `on_reject`,
    `ReconfigureTraveler`, `SetTravelerLocation` and `OfferAssignment`, accepted by a person. `Step.Confirmed`,
    `Step.Waived`, `Step.HoldLifted`, inspection result and verify, and assignment confirm are not proposable and
    no delegation policy (ADR-0029) may name them.
    Why: the doer-never-confirms rule and the hold rule must not be reachable by automation.
    Consequence: these commands never enter any module's `proposable` list, and each carries `delegation:
    excluded:<reason>` in its `CommandSpec.meta` (ADR-0029 decision 7, closed exclusion list). The ADR-0029 build
    (row 9 brief) must state a never-delegable list and a test that walks both the proposable and the delegable
    lists. The propose tools themselves are not in RT-1. **Changed 2026-12-13 (plan check F20, F3).**

18. **Text-channel tiers follow ADR-0037 decision 8.** Tier A (code reply): `RecordStep`, `HoldStep`, a
    **person's** accept or decline of an assignment made to them, on my way, on site, done, can't make it. Tier B
    (one-time link to a signed-in page): a **party's** accept (it binds a company), step confirm, assignment
    confirm, inspection verify of a hold. Tier C (never over text): route publish, waive, reconfigure, any value or
    money line. Why: a party supervisor's accept commits the company and belongs with sign-offs (ADR-0037 d8).
    Consequence: RT-2b adds the codes after the pilot's ADR-0037 build. **Changed 2026-12-13 (plan check F17).**

19. **Schedule feeding is proposals only.** A traveler may link to one schedule activity. Confirmed step credit
    rolls up to an evidence-backed percent complete per activity, offered to the planner at the update; a fragnet
    export of a route comes when a planner asks; an open hold or blocked step on a linked activity is shown as a
    candidate constraint a person raises. Throughline never writes the planning tool's logic.

20. **Credit follows confirmation and feeds progress and earned value.** Earned = step weight × (quantity confirmed
    ÷ quantity planned, or 1). It feeds `awp.IwpProgress` as a new source (the route version stands where the edition
    stands) for scope items with a traveler; manual rules of credit stay for scope without one. Earned value rolls
    up by item, package, cost code and period (world time). In Strict, time on and off per step gives actual against
    earned hours. The AWP progress engine has no cross-module source and no recompute trigger today: RT-1 builds a
    progress-source interface in `awp` (a source registers, and a confirmed step fact triggers the IWP recompute)
    as its own builder piece, with parity on both adapters. **Changed 2026-12-13 (plan check F10):** the source
    interface is new work, not a ticket.

21. **Sign-off names a fine access word; row 9 grants it.**
    What: a step's `sign` names one word of the form `route.sign.<pack>.<step kind>` (for example
    `route.sign.piping.weld_visual`) and the party role it belongs to. Publish refuses a word not in
    `schema/settings/access-words.yaml`. Until row 9's ADR lands, a route may not name a fine word, and sign-off steps
    use `route.step.confirm`. Because a grant will carry a validity period and a fact carries world time, "was this
    person qualified on the day" becomes a query.
    Consequence: row 9 has a concrete first job; no grant model is designed here.

### E. The Assignment

22. **One record `assign.Assignment` for field work at every job size, CM and self-perform.**
    What: key allocated (`P123-ASG-0001`); **what**: lines, each a traveler step (traveler id, step key), a plain
    line of work (text, quantity, unit), or a source (a requisition, an IWP); **who**: a reference, never free text,
    of kind `person` (account), `crew` (a crew record, RT-2) or `party` (`correspondence.Party`); **when**: a window
    (date and shift for site work, start and end to the hour for a visit); **where**: a work area, location
    reference or address; `parent_id` for a nested assignment; value basis per line (cost code and budget hours,
    or a contract line and unit rate). Statuses by the workflow engine: Offered, Accepted, Declined, Countered, On
    the way, On site, Done, Confirmed, Missed, Cancelled. The move into On the way keeps the guard
    `no_open_blocking_constraints` (phase `start`).
    Why: the promise and the result both need a record, and an assignment cuts across travelers.
    Consequence: new record type and workflow file (human gate); the requisitions work order and the weekly
    commitment fold in (decisions 24, 25). Built in steps: RT-1 has the `person` assignee only and the states
    Offered, Accepted, Done, Confirmed, Cancelled, online only, on the web form fill already built
    (`tl_web/pages/forms.py`); RT-2a adds Declined, Countered, On the way, On site, Missed, the `crew` assignee and
    the `party` assignee as a reference whose accept an internal account records on the party's behalf; RT-2b adds
    the party's own signed-in accept and nested assignments. **Changed 2026-12-13 (plan check F4, F15, F16):** the
    staging is new.

23. **The rules of who.** Offer: `assign.offer` (user). Accept, decline, counter: the assignee person, the crew's
    foreman, or a party's signed-in supervisor (until RT-2b, an internal account records a party's accept and is named
    as the recorder). Confirm: `assign.confirm` (controller), never the assignee and never the doer of any step fact
    under it; confirming an assignment confirms each step fact under it in the same unit of work.
    - **The doer** of a step attempt is every account named in `recorded_by` of every `Step.Recorded` fact of that
      attempt (first fact and corroborations), plus the proposer and the person a channel proposal came from,
      read from the ledger, never from the body. The envelope `actor` is not used: it is outside the event hash and
      is the accepting person for an accepted proposal (decision 12).
    - **What the confirmer saw**: the confirm carries the ids of the fact events the confirmer saw for each line
      (no per-traveler `expected_version`, which a corroborating fact would break). It is refused when a newer fact
      disagrees with them (quantity, lot), when a step is held or void, when a traveler is hidden from the confirmer
      (answered as missing, ADR-0016) or belongs to another project. A newer agreeing fact does not refuse it. The
      writer lock serialises the unit of work; the hash chain is per scope, so one unit across travelers is sound.
    - **Two words**: `assign.confirm` writes `Step.Confirmed` only when the actor also holds `route.step.confirm`;
      neither word implies the other, `schema/settings/access-words.yaml` states it beside both words, and a walk
      test proves an actor with one word is refused.

    Missed: a person marks it after
    the window; the list shows overdue lines but no job writes Missed. Reassign is cancel plus a new offer with
    `reassigned_from`. **Reliability** is kept promises over accepted promises per assignee and period (Done inside
    the window, later Confirmed); weekly PPC is the same figure at week grain. A **nested** assignment (party to its
    own people) is owned by that party and hidden from every other reader, the CM included, unless the party shares
    it. Why: the doer rule is only as good as the record of who did the work; a body or an unhashed envelope field
    can be wrong. Consequence: the security review checks the doer set, the seen-facts refusals and the two-word
    walk (spec Sec-2). **Changed 2026-12-13 (plan check F5, F6, F7, F16):** the doer set, the seen fact ids, the
    refusal list, the two-word rule and the internal recorder are new. **Owner question** (OQ1 below): should the
    envelope `actor` be covered by the event hash?

24. **The requisitions work order folds into the Assignment (a reshape, ADR-0034).** Approval of a requisition opens
    an Assignment whose line is the requisition (kind, hours planned and actual kept) instead of a
    `requisitions.WorkOrder`. The record type, its workflow file, numbering `WO`, routes `/work-orders`, `tl wo`, the
    web page and the TUI text go; `requisitions.schedule`, `.assign`, `.start`, `.complete`, `.close` become
    `assign.*` words. Requisitions keep raise, edit, approve, reject, cancel, fulfil. It is built after RT-2a (it
    needs On the way for the start guard and the `party` assignee for `assigned_to`), as its own work-order piece.
    **Changed 2026-12-13 (plan check F2):** timing and split.

25. **The weekly commitment becomes the week's view of assignments.** `awp.WeeklyPlan` stays (week, close, PPC); the
    `awp.WeekCommitment` table and its `foreman` text go; a commitment is an Assignment with window = the week, line =
    the IWP, assignee = a person or crew; `propose_week_commitment` becomes the assign module's offer proposal. CWP
    `assigned_party` becomes a party reference. Built after RT-2a (it needs the `crew` assignee), as its own
    week-commitment piece. **Changed 2026-12-13 (plan check F2):** timing and split.

26. **Money stops at a confirmed, valued completion line.** On confirm, each line yields a completion row
    (assignment, line, quantity, unit, value basis, cost code, party, world-time period). A controller exports it as
    CSV under the rules of ADR-0019 decision 8 (class filter, formula cells quoted, CLI act, no HTTP or MCP route).
    No quote, invoice, payment or tax. The completion rows and the export are built in RT-3 (1 ticket, Sec-5).
    **Changed 2026-12-13 (plan check F13):** scheduled; it was in no increment.

### F. Visibility

27. **The Traveler stays internal; other parties see linked records they are granted.** Per-step visibility inside
    a record is not built. An outside party sees (a) the inspections it attends, with the piece and "ready for you",
    and (b) the assignments made to it, each carrying copies of the step names, instructions and forms it needs,
    taken at offer. Neither carries other parties' names, steps or values. A hidden traveler, assignment or
    inspection answers as one that never existed (ADR-0016), on every route, tool, QR card, feed card and export.
    Party-scoped reading is a change to the confidentiality engine and waits for the external-accounts design. Until
    then a party role on a step (the client at a hold) is stored with no party reader, and an internal account records
    the inspection result for the client. **Changed 2026-12-13 (plan check F16).**

## What this ADR does not decide
- The technical register (named the technical data app until 2026-12-19) and its discipline packs (row 6): item identity, numbering, import, model-object mapping.
  Routes are what a pack will declare; the pack design is its own ADR.
- Quote, invoice, payment, pay applications, tax.
- Per-step visibility, external party accounts and party-scoped clearance.
- The fine-word grant model (row 9), the crew and roster record (RT-2 design), the phone outbox (SF-CREATE).

## Consequences
- Contracts changed: new route file format (frozen at merge); new modules `route` and `assign`; record types
  `route.Traveler`, `assign.Assignment`; projections `cur_route_traveler_step`, completion rows; events of decision
  12 and the assignment workflow; access words `route.view`, `route.traveler.create`, `route.step.record`,
  `route.step.hold`, `route.step.confirm`, `route.step.waive`, `assign.view`, `assign.offer`, `assign.accept`,
  `assign.confirm`; a new progress source in `awp`; `requisitions.WorkOrder` and `awp.WeekCommitment` removed; the
  OpenAPI baseline loses `/projects/{project}/work-orders*` and changes `/awp/weeks*` (intended break, to the
  orchestrator); `ScanCardProvider` rows for traveler and assignment (ADR-0030).
- Tickets re-issued: roadmap row 4's workflow-engine slice and row 5's ITP template are withdrawn; REQ-1 lands first.
- Gates affected (owner, each with an APPROVALS line): acceptance of this ADR; schema merge of `route`, `assign` and
  the requisitions and awp reshape; the two new record types; the access words; confidentiality subject rows and the
  five-reader walks; the route file format freeze; the OpenAPI baseline break (one merge, at the fold-in); the
  security review per increment with its Sec rows and commit range (decisions 17, 23, 26, 27); the MCP allow lines
  of any route or assign tool (an owner APPROVALS line); the ADR-0031 amendment for a queued `HoldStep` (deferred,
  decision 16); party visibility (separate ADR).

## Open questions for the owner
1. **OQ1, actor in the event hash.** The doer check reads a payload stamp because the envelope `actor` is outside
   the event hash. Should `actor` be covered? This is the coverage question ADR-0026 already holds for the owner
   (decision 7, "Ledger hash v2", over all envelope fields; "Cheap now" item 3; open question 1). Default: no change
   in this ADR; the payload stamp stands, and hash v2 covers `actor` when built.

## Alternatives considered
| Option | Why not |
|---|---|
| Grow the workflow engine to hold steps | One current state; cannot show parallel, repeated or reworked steps (memo §5) |
| Traveler with a current holder, no Assignment | Mixes the piece's history with the dispatching's; no promise to measure |
| Per-step visibility inside the Traveler | A confidentiality-engine change; linked records reuse "hidden equals missing" as built |
| Keep work order and weekly commitment beside the Assignment | Three half-assignments with free-text assignees |
| Own quote, invoice and payment | A new product area with tax and payment duties, absent from the brief |
| Routes as ledger records | Configuration belongs with schema packages and their pins; a version must never drift |
