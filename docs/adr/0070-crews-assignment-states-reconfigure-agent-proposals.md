# ADR-0070 — Crews, assignment states, reconfigure and agent proposals (RT-2a)

Status: proposed
Date: 2026-12-19
Deciders: RT-2a design session (draft); the owner decides (schema, record type, access words, delegation marks, route
module interface, MCP allow lines)
Brief sections: §5.2, §11.3, §18.12, §25.5; ADR-0040 (amended here), ADR-0051, ADR-0029, ADR-0027, ADR-0016

## Context
ADR-0040 staged the Assignment: RT-1 built a person assignee and five states; d22 gives RT-2a the crew and party
assignees and the states Declined, Countered, On the way, On site and Missed; d15 and d12 give it reconfigure and
location; d17 lets agents propose six commands, and RT-1 marked all eleven commands `excluded:reserved` (RT-1 D19).
ADR-0040 does not design the crew record ("the RT-2 design"), does not say who the "assignee" is for a crew, names a
`user` word for reconfigure, and gives no way for `route` to refuse a confirm on a step under an assignment, because
`assign` depends on `route`. ADR-0051 (quality) already takes the subject registry, `subtype`, waive, add and void.
The design is `docs/build-spec/module-designs/route-crew-and-agents.md`; this ADR fixes only what changes a contract.

## Decision
1. **Crew record.** New record type `assign.Crew` (numbering `CRW`, offline `none`, workflow Active and Disbanded) with
   members and a foreman by date span, as events `Crew.Formed`, `Crew.MemberAdded`, `Crew.MemberEnded`,
   `Crew.ForemanSet`, `Crew.Disbanded`. Members are person accounts. A span never starts or ends before the server date.
   A crew is its own subject at the lowest class: no `SUBJECT_LINKS` row, no `ConfidentialSource`. New word
   `assign.crew.manage` (`controller`).
2. **Assignee kinds and the assignee set.** `AssigneeKind` gains `crew` and `party`. The assignee set, refused at
   every confirm of the assignment and its lines, is: the person; every member or foreman of the crew on any day of the
   window, read from the crew's events at confirm time; for a party, every internal account that recorded an act for
   it. A party's acts are recorded by an internal account holding the new word `assign.party.record` (`controller`),
   with `recorded_by` and `for_party` in the payload, until RT-2b. The offer refuses lines that an account of the
   assignee set cannot read on the offer day (one fixed text that names no traveler).
3. **Assignment workflow version 2.** States Offered, Accepted, Declined, Countered, On the way, On site, Done,
   Confirmed, Missed, Cancelled; commands `DeclineAssignment`, `CounterAssignment`, `AnswerCounter`, `MarkOnTheWay`
   (guard `no_open_blocking_constraints` phase `start`), `MarkOnSite`, `MarkMissed`; `OfferAssignment` gains
   `reassigned_from`. Missed is written only by a person holding `assign.offer`, outside the assignee set, after the
   window's last day (server date). Version 1 is replaced, not kept (ADR-0034).
4. **Reconfigure is a controller act with a previewed delta, and routes resolve through adoption pins.**
   `ReconfigureTraveler` carries the `delta_hash` of a pure preview and is refused when the delta changed; it never
   voids a step that has a fact, confirmation, hold, waiver or inspection result. New word
   `route.traveler.reconfigure` (`controller`), replacing ADR-0040 d12's `route.traveler.create` for
   `Traveler.Reconfigured`. `CreateTraveler` and `ReconfigureTraveler` resolve a route through the project's adopted
   package version (closing RT-1 Q5). `SetTravelerLocation` is a fact under `route.step.record`, as ADR-0040 d12 says.
5. **Confirm guards.** `route` declares the entry-point group `throughline.route.confirm_guards` (a pure, batched read
   returning refused step keys with a fixed reason). `ConfirmStep` and `RefuseStep` apply every registered guard.
   `assign` registers one: a step whose current attempt is on an open assignment line is confirmed only through the
   assignment. Separate from ADR-0051 d4 ready blockers, which change readiness; a guard changes only the confirm.
6. **Agents.** The four list and detail reads of travelers and assignments, and the new crew, reliability,
   reconfiguration-due and open-lines reads, open to agents holding the view word, at the lowest clearance;
   `my_work_today` stays closed. Proposable: `CreateTraveler`, `RecordStep`, `SetTravelerLocation`,
   `ReconfigureTraveler`, `OfferAssignment`. Delegation marks: `eligible` for `CreateTraveler`,
   `SetTravelerLocation`, `OfferAssignment`; `excluded:reserved` for every other route and assign command;
   `excluded:access` for the crew commands. `AddStep` is not proposable (ADR-0051 d8 overrides ADR-0040 d17). A test
   walks every module's proposable and `eligible` lists against a closed never-delegable list. No policy accepts in
   RT-2a: shadow mode starts with the ADR-0029 build.
7. **Late photo window.** `RecordStep` joins `photo_window.WINDOWED`: with an upload, the late window is
   `forms.late_accept_hours_with_photo`; without, 72 h.

## Consequences
- Contracts changed: record type `assign.Crew`, its events and workflow file; `AssigneeKind` values; the assignment
  workflow file (version 2) and six commands; event `Traveler.Reconfigured` and `Traveler.LocationSet` (named in
  ADR-0040, first built here); three access words; the entry-point group `throughline.route.confirm_guards`; the
  route resolution through adoption pins (CreateTraveler's body loses the package version); delegation marks on
  three commands; six MCP read tools and five propose tools; `WINDOWED` gains one member.
- Amends ADR-0040: d12 (reconfigure word), d17 (proposable list; marks), d22 (crew record shape), d23 (assignee set
  for crew and party; Missed by `assign.offer`). ADR-0051 is unchanged.
- Tickets re-issued: none of RT-1. The technical register's design line "when RT-2a turns `on_reject` on" becomes RT-3.
- Gates affected (owner, APPROVALS lines): this ADR; schema merge of `assign` (crew, workflow v2) and `route` (two
  events); the record type; numbering `CRW`; the three words; the route module interface (confirm guards; core
  interface review); delegation marks and proposable exclusions (permission-pin class); MCP allow lines and
  `AGENT_MAY` rows; the security review of the increment (Sec-2, Sec-3, Sec-6, and Sec-4 for `assign.Crew`).

## Alternatives considered
| Option | Why not |
|---|---|
| A crew as a party, or as a role grant | A party is another company; a role has no dates and no foreman, and the assignee set needs both |
| A crew record governed by a class (a `ConfidentialSource`) | No case needs a hidden crew; it would cost hidden-SQL bytes with 347 spare |
| Assignee set = the crew's current members | Removing a member before the confirm would let them confirm their own crew's work |
| Reconfigure under `route.traveler.create` (ADR-0040 d12) | Changing inputs can drop demanded steps: a waiver by a `user` word |
| Refuse the confirm through ADR-0051 ready blockers | A done step would show as not ready; the confirm rule is not a readiness rule |
| Mark `RecordStep` `eligible` | A fact attests work; an attestation by policy has no person behind it |
| Missed written by a job after the window | Owner default RQ4: a person marks it |
