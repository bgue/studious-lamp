# ADR-0070 — Crews, assignment states, step guards, reconfigure and agent proposals (RT-2a)

Status: accepted (owner defaults of `docs/tickets/P2-RT2A/OWNER-QUESTIONS.md`, 2026-12-30)
Date: 2026-12-19 (revised the same day after the RT-2a plan check, F1 to F14)
Deciders: RT-2a design session (draft); the owner decides (schema, record type, access words, route module interface,
the adoption compatibility break, MCP allow lines)
Brief sections: §5.2, §11.3, §18.12, §25.5; ADR-0040 (amended here), ADR-0051, ADR-0029, ADR-0027, ADR-0016

## Context
ADR-0040 staged the Assignment: RT-1 built a person assignee and five states; d22 gives RT-2a the crew and party
assignees and the states Declined, Countered, On the way, On site and Missed; d15 and d12 give it reconfigure and
location; d17 lets agents propose six commands, and RT-1 marked all eleven commands `excluded:reserved` (RT-1 D19).
ADR-0040 does not design the crew record, does not say who the "assignee" is for a crew, names a `user` word for
reconfigure, and leaves route matching `assignee_id = actor` in its record and confirm checks (`step.py`,
`confirm.py`), which a crew member would pass. ADR-0051 (quality) already takes the subject registry, `subtype`,
waive, add, void, `sign` and ready blockers. The design is `docs/build-spec/module-designs/route-crew-and-agents.md`.

## Decision
1. **Crew record.** New record type `assign.Crew` (numbering `CRW`, offline `none`, workflow Active and Disbanded) with
   members and a foreman by date span: events `Crew.Formed`, `Crew.MemberAdded`, `Crew.MemberEnded`, `Crew.ForemanSet`,
   `Crew.Disbanded`. Members are person accounts. A span never starts or ends before the server date. Disband never
   refuses because of assignments. A crew is its own subject at the lowest class: no `SUBJECT_LINKS` row, no
   `ConfidentialSource`. New word `assign.crew.manage` (`controller`).
2. **Crew assignee and the assignee set.** `AssigneeKind` gains `crew`. The assignee set is the person, or every member
   or foreman of the crew on any day of the window, read from the crew's events at the time of the check. Only the set
   records facts under the assignment and reports it; the foreman accepts. The set of every assignment that ever held a
   line for a step attempt (except one declined before acceptance) never confirms or refuses that step or confirms the
   assignment. An offer that an account of the set could not read is refused with `MSG_UNKNOWN_ASSIGNEE`.
   `MarkAssignmentDone` needs, on every step line, a fact of the current attempt citing the assignment and recorded
   by the set. The `party` kind and its internal recorder move to RT-2b (ADR-0040 d22 staging amended).
3. **Assignment workflow version 2.** States Offered, Accepted, Declined, Countered, On the way, On site, Done,
   Confirmed, Missed, Cancelled; commands `DeclineAssignment`, `CounterAssignment`, `AnswerCounter`, `MarkOnTheWay`
   (guard `no_open_blocking_constraints` phase `start`), `MarkOnSite`, `MarkMissed`; `OfferAssignment` gains
   `reassigned_from`. `AnswerCounter` and `MarkMissed` are acts of the offerer or a holder of `assign.confirm`, outside
   the assignee set; Missed only after the window's last day (server date). Version 1 is replaced (ADR-0034).
4. **Step guards.** `route` declares the entry-point group `throughline.route.step_guards`: a pure read
   `(conn, actor, phase, items) -> {item: reason}` for phases `record` and `confirm`, applied by `RecordStep`,
   `ConfirmStep` and `RefuseStep`. It fails closed: guards only refuse; an exception refuses and rolls back; a guard
   gets a read-only connection; when the installed `assign` module's guard is missing or fails to load, every guarded
   command is refused. `assign` registers one (assignee set and open line, decision 2). Route's own
   `assignee_id = actor` checks are removed. Separate from ADR-0051 d4 ready blockers.
5. **Reconfigure is a controller act over a full preview.** `ReconfigureTraveler {traveler, target_version, delta_hash,
   reason}` is refused unless `delta_hash` equals the hash of a fresh preview that lists added, voided, changed
   definitions, kept_worked (work done or on an open assignment line) and the earned percent before and after. It never
   voids or redefines a kept_worked step. New word `route.traveler.reconfigure` (`controller`), replacing ADR-0040
   d12's `route.traveler.create` for `Traveler.Reconfigured`. `SetTravelerLocation` is a fact under
   `route.step.record`.
6. **One adoption resolver.** `resolve_adopted_route` resolves every route (route, quality `RaiseIssue`, register
   `CreateTravelers`, seeds) through the project's adopted package version; command bodies lose the package version.
   This is an intended compatibility break (OpenAPI and command bodies) for the orchestrator and the owner; it merges
   after its callers exist, with them.
7. **Agents.** The four list and detail reads of travelers and assignments and the crew reads open to agents holding the
   view word, at the lowest clearance; `my_work_today`, the reconfiguration-due list, open lines per step and the
   preview stay closed. Proposable: `CreateTraveler`, `RecordStep`, `SetTravelerLocation`, `ReconfigureTraveler`,
   `OfferAssignment`. **Every** route and assign command keeps `delegation: excluded:reserved` until the ADR-0029 build
   lands. `AddStep` is not proposable (ADR-0051 d8 overrides ADR-0040 d17). A test walks every module's proposable and
   `eligible` lists against a closed never-delegable list.
8. **Late photo window, online half.** `RecordStep` with at least one upload uses `late_window_hours` (it joins
   `WINDOWED`), counting only the actor's own unclaimed uploads received inside that window; without one, 72 h. The
   queued half waits for the outbox.

## Consequences
- Contracts changed: record type `assign.Crew`, its events and workflow file; `AssigneeKind` value `crew`; the assignment
  workflow file (version 2) and six commands; events `Traveler.Reconfigured` and `Traveler.LocationSet` (named in
  ADR-0040, first built here); two access words; the entry-point group `throughline.route.step_guards`; the route
  resolution through adoption pins (command bodies lose the package version); six MCP read tools and five propose
  tools; `WINDOWED` gains one member.
- Amends ADR-0040: d12 (reconfigure word), d17 (proposable list; no `eligible` mark yet), d22 (crew record; party kind
  to RT-2b), d23 (assignee set; Missed by the offerer or a confirmer). ADR-0051 is unchanged.
- Tickets re-issued: none of RT-1. The register design's "when RT-2a turns `on_reject` on" becomes RT-3. P2-QUAL U1a
  and P2-REGISTER `CreateTravelers` call `resolve_adopted_route` once it merges.
- Gates affected (owner, APPROVALS lines): this ADR; schema merge of `assign` (crew, workflow v2) and `route` (two
  events); the record type; numbering `CRW`; the two words; the route module interface (step guards; core interface
  review); the adoption compatibility break; `AGENT_MAY` rows, MCP allow lines and proposable exclusions
  (permission-pin class); `WINDOWED`; the security review of the increment.

## Alternatives considered
| Option | Why not |
|---|---|
| A crew as a party, or as a role grant | A party is another company; a role has no dates and no foreman, and the assignee set needs both |
| A crew record governed by a class | No case needs a hidden crew; it would cost hidden-SQL bytes with 347 spare |
| Assignee set = the crew's current members | Removing a member before the confirm would let them confirm their crew's work |
| Route keeps `assignee_id = actor` and adds a crew join | Route would read crew spans; one rule in two modules |
| Refuse the confirm through ADR-0051 ready blockers | A done step would show as not ready |
| A guard group that fails open when a guard is absent | The doer rule would depend on a plugin loading |
| Reconfigure under `route.traveler.create` | Changing inputs can drop demanded steps or move credit: a waiver by a `user` word |
| Mark `CreateTraveler`, `SetTravelerLocation`, `OfferAssignment` `eligible` now | A policy could flip a scope item to route credit; no clause needs it; ADR-0029 is not built |
| Missed by any `assign.offer` holder | Hurts a named person's record on the word of anyone who may offer |
| Keep the package version in command bodies and add adoption beside it | Two ways to name a route; the pin would be advisory |

## Amendments (2026-12-30, from the re-plan and its check; owner review PENDING)
- **d2, the assignee set of a crew**: every member or foreman on any site day from the earlier of the window's start and the day the work was
  accepted, to the later of the window's end and the day it was reported done or cancelled. The window alone would let someone who joined late,
  or left after working early, confirm the crew's own work. The first day is also no later than any day the assignee was on the way or on site or
  did work recorded under the assignment; whoever accepted, countered with success, travelled or reported done is in the set by name. Work on a
  step of the assignment that one of the crew recorded under no assignment (an offer still open cannot be named) adds everyone who was in the
  crew on the day it was done, also when the offer was withdrawn.
- **d3**: `CancelAssignment` also takes a Done assignment (offerer or controller, with a reason), so refused work can be offered again.
- **d4**: guards have three phases (record, confirm, waive) and answer with a kind and a text. Refusing a step asks the set rule only, never the
  open line, so a wrong step can be refused while its assignment is open.
