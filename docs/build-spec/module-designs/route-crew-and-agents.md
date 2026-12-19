# Route and Assignment, second increment (RT-2a): crews, more states, route acts, agents, the RT-1 follow-ups

Purpose: the design from which the increment plan `docs/tickets/P2-RT2A/README.md` and ADR-0070 (proposed) are cut.
Status: design v0.1, 2026-12-19, proposed; plan check pending (in the README). No code here.
Contract it extends: ADR-0040 (accepted), amended by ADR-0051 (proposed; quality). Brief §5.2, §11.3, §18.12, §25.5.

Inputs read: ADR-0040, ADR-0051, ADR-0029 (delegation), ADR-0027 (agent-first layer); `specs/route-memo.md`,
`specs/dispatch-memo.md`, `specs/route-assignment.md` (RT-2a row, Sec rows, rename inventory section 3); report
`docs/reports/P2-RT1.md`; `docs/tickets/P2-RT1/STATE.md` (D19, D21, D27, D28, D32, D39, D44, TRAPS) and `README.md`;
`DEFERRED.md` "P2-RT1 follow-ups" and the pre-live checklist; `LEARNINGS.md` L-P2-RT1-1 to -9; `process-v3.md`
(section 9: confidentiality test RUNS deferred, design kept); `docs/tickets/P2-QUAL/README.md` (pieces U0, U2a, t1);
`module-designs/technical-register.md` (section 1.5, 3.2, demo clause 7); the module-acceleration study (scratch).
Facts read in the tree at `1e2311583`: `schema/modules/assign/assignment.yaml` (`AssigneeKind` = `person` only),
`schema/fixtures/workflows/assign-assignment.yaml` (five states), `tl_mod_route/module.py` (six commands, all
`excluded:reserved`), `tl_core/confidentiality.py` (`SUBJECT_LINKS` 22 rows, `_HOPS = 2`), `tl_core/files/photo_window.py`
(`BASE_HOURS = 72`, `WINDOWED` = three Raise commands), `tl_mod_route/route_source.py` (registry only, no adoption pin),
`schema/settings/access-words.yaml` (ten route and assign words). No `core.DelegationPolicy` exists: ADR-0029 is
accepted and not built.

## 0. The answer in one paragraph

RT-2a makes the Assignment usable at site scale and opens the module to agents, without a new confidentiality hop.
A **crew** is a small record `assign.Crew` (members and foreman by date) that is its own subject at the lowest class,
so it costs no `SUBJECT_LINKS` row and no hidden-SQL bytes. An assignment may name a person, a crew or a party; the
**assignee set** (the person; every crew member and foreman on any day of the window; the party's recorder) may never
confirm. The assignment gains Declined, Countered, On the way, On site and Missed (a person marks Missed, never a job),
and reassignment is a new offer that names `reassigned_from`. The route gains **reconfigure** (a previewed delta that
adds and voids steps, never touching worked steps) and **location**, and travelers resolve their route through the
project's **adoption pin**. Agents read travelers and assignments at the lowest clearance and **propose** five commands
(create, record, location, reconfigure, offer); a person with the word accepts; three of them are marked delegation
`eligible`, which does nothing until the ADR-0029 build starts shadow mode. The RT-1 follow-ups that block field use
(web evidence capture, the photo window, ConfirmStep under an open assignment, the offer filter, the `form_code` lock)
are closed here; the rest are assigned to the piece that owns them.

## 1. What RT-2a takes, what quality U0 takes, what stays out

ADR-0051 (quality) amends ADR-0040 and P2-QUAL builds its route parts first. RT-2a builds none of them.

| Item | Owner | Where |
|---|---|---|
| Route subject registry (traveler subjects declared by modules, a pure `when` reader per type), a traveler never a subject | P2-QUAL **U0** | ADR-0051 d1 |
| `applies_to.subtype` | P2-QUAL **U0** | ADR-0051 d2 |
| `WaiveStep`, `AddStep`, `VoidTraveler`, word `route.traveler.void`, events `Step.Waived`, `Step.Added`, `Traveler.Voided` | P2-QUAL **U0** | ADR-0051 d8 |
| `sign` key (module words), ready blockers, refusals of assignment lines and codes on issue travelers | P2-QUAL **U2a** | ADR-0051 d3, d4, d6 |
| `Inspection.Planned` without `record_id` (DEFERRED row) | P2-QUAL **t1** (wave 1, beside U0) | P2-QUAL README |
| `cur_route_traveler.class` (the traveler as a confidentiality source) | technical register **U3a** | ADR-0043, register design 2.5 |
| Crew record, crew and party assignees, Declined, Countered, On the way, On site, Missed, reassign, reliability | **RT-2a** | ADR-0040 d22, d23; this file section 2 |
| `ReconfigureTraveler`, `SetTravelerLocation`, adoption-pin resolution, the reconfiguration-due read | **RT-2a** | ADR-0040 d12, d15; section 3 |
| Surfaces (web, CLI) for waive and hold on the traveler page, over U0's commands | **RT-2a** (ticket, after U0 merges) | section 3.5 |
| Agent reads, propose tools, delegation marks | **RT-2a** | ADR-0040 d17; section 4 |
| RT-1 follow-ups listed in section 5 as "RT-2a" | **RT-2a** | section 5 |
| `on_reject` turned on (repair steps offered from an inspection reject) | **RT-3** (unchanged); U0's `AddStep` covers a repair by hand meanwhile | ADR-0040 d6, d13; the register design's "when RT-2a turns that key on" is corrected to RT-3 (relay to the register) |
| Party signed-in accept, nested assignments, text codes | **RT-2b** | ADR-0040 d18, d22 |
| Message-routing rename | **separate unit P2-RN** (section 7) | spec section 3 |

ADR-0040 d17 lets an agent propose `AddStep` from `on_reject`; ADR-0051 d8 makes `AddStep` never proposable. The later
ADR wins: RT-2a proposes no `AddStep`. When RT-3 turns on `on_reject`, that ADR decides again.

## 2. Crews, assignees and the assignment's life

### 2.1 The crew record
`assign.Crew`, key allocated (`P123-CRW-0001`, numbering pattern `CRW`), project scope, offline class `none`.

| Field | Rule |
|---|---|
| `name` | 1 to 80 characters, unique among live crews of the scope (refused with one text) |
| `trade` | optional, 1 to 40 characters (free text until the `labour` key of RT-3 needs codes) |
| members | projection `cur_assign_crew_member` (crew id, account id, `from`, `to` nullable), one row per membership span |
| foreman | projection `cur_assign_crew_foreman` (crew id, account id, `from`, `to`); at most one foreman per day; the foreman is a member on those days |
| status | Active, Disbanded (workflow file `assign-crew.yaml`; Disbanded is final and refused while an assignment to the crew is Offered to On site) |

Events (catalog under `assign`): `Crew.Formed`, `Crew.MemberAdded {account_id, from}`, `Crew.MemberEnded {account_id, to}`,
`Crew.ForemanSet {account_id, from}`, `Crew.Disbanded`. All acts, online only, word `assign.crew.manage` (new, table word
`controller`; owner question RQ-A1). A member must be an account of kind person (an `agent:` or `sim` account is
refused at add, the binding rule of P2-FIELD D12). Dates are project-local days; membership never changes the past:
`from` and `to` may not be earlier than the server date (a correction of the past is a new span with a reason,
not an edit), so "who was in the crew on that day" is a stable query for the doer and assignee checks.

**Confidentiality.** A crew names no subject and declares no `ConfidentialSource`: it is its own subject at the lowest
class (as an assignment of plain work lines is, RT-1 S4). It adds **no `SUBJECT_LINKS` row** and no hidden-SQL bytes
(spare 347 bytes, `test_hidden_sql_size`). What a crew page shows of the crew's work is read through the assignment
views under the viewer filter, so a hidden assignment is absent from the crew page, from its counts and from the
reliability figures, exactly as a missing one (ADR-0016). A crew name is not record text of any other record.

### 2.2 Assignees
`AssigneeKind` gains `crew` (a crew id of the same scope) and `party` (a `correspondence.Party` id). The assignee is a
reference, never free text (ADR-0040 d22).

| Kind | Accepts, declines, counters | Reports on the way, on site, done | **Assignee set** (never confirms) |
|---|---|---|---|
| person | the person | the person | the person |
| crew | the crew's foreman on the day of the act | the foreman or any member on the day of the act | every account that was a member or foreman of the crew on any day of the window, read from the crew's events at confirm time |
| party | an internal account holding `assign.party.record` (new, `controller`), named as `recorded_by` with `for_party` in the payload (ADR-0040 d23, until RT-2b) | the same recorder | the recorder(s) of every act on the assignment |

The offer checks, as the viewer of each account in the assignee set **on the offer day**, that every line's traveler
is readable; otherwise it is refused with one fixed text that names no traveler ("a member of this crew may not read
this work"). An account added to a crew later who cannot read a line simply does not see it (the my-work read runs as
that account's viewer). An offer to a party is refused when the offerer cannot read the party, with the text of a
missing party. The party's name on an assignment page is read through the party read of the viewer, never copied.

### 2.3 States and moves (workflow `assign-assignment.yaml` version 2, replacing version 1: ADR-0034, nothing deployed)
Offered, Accepted, Declined, Countered, On the way, On site, Done, Confirmed, Missed, Cancelled.

| Move | From | To | Command | Who (beyond the word) |
|---|---|---|---|---|
| accept | Offered | Accepted | `AcceptAssignment` (exists) | acceptor of 2.2 |
| decline | Offered, Countered | Declined (final) | `DeclineAssignment {reason}` | acceptor |
| counter | Offered | Countered | `CounterAssignment {window_start, window_end, shift?, reason}` | acceptor |
| answer counter | Countered | Accepted (with the countered window) or Offered (original window stands) | `AnswerCounter {accept: bool}` | `assign.offer`, not in the assignee set |
| on the way | Accepted | On the way | `MarkOnTheWay` | reporter of 2.2; guard `no_open_blocking_constraints` phase `start` (ADR-0040 d22; a constraint may now be raised on an assignment) |
| on site | Accepted, On the way | On site | `MarkOnSite` | reporter |
| done | Accepted, On the way, On site | Done | `MarkAssignmentDone` (exists; gains the two sources) | reporter |
| confirm | Done | Confirmed | `ConfirmAssignment` (exists) | RT-1 rules plus the assignee set of 2.2 |
| missed | Accepted, On the way, On site | Missed (final) | `MarkMissed {reason}` | `assign.offer`, not in the assignee set, only when the server date is after `window_end` |
| cancel | Offered, Countered, Accepted, On the way | Cancelled (final) | `CancelAssignment` (exists) | as RT-1 |

No job, rule or agent writes Missed (RQ4, owner default kept). The list and my-work show an overdue Accepted line as
"overdue", a read, not a state. **Reassign** is a new offer: `OfferAssignment` gains an optional `reassigned_from`
naming a Declined, Missed or Cancelled assignment of the same scope that the offerer can read (a hidden or unknown one
answers as missing); its open lines are not copied, the offerer names lines again, and the line check refuses a step
already on an open line (RT-1 `MSG_STEP_ON_ASSIGNMENT`). **Lines stay frozen** after the offer; a counter changes the
window only.

### 2.4 Reliability and the week
`reliability(conn, viewer, scope, assignee, period)` (pure view): kept = assignments Done on or before `window_end` and
later Confirmed; promised = assignments that reached Accepted; per assignee (person, crew, party) and per period (day,
week). Missed, Declined and Cancelled-after-accept count as promised and not kept; Declined before accept is not a
promise. Counts run after the viewer filter and before any limit, so a hidden assignment is not counted. Weekly PPC
from assignments is the same figure at week grain; the AWP weekly plan is not changed in RT-2a (the week-commitment
fold-in FI-WK follows RT-2a and consumes this read).

### 2.5 The doer rule, extended
Unchanged: the doer set of a step attempt is every `recorded_by` of its facts, each fact's proposer and the channel
sender, read from the ledger. Added: a crew or party assignment's **assignee set** (2.2) is refused at confirm for every
line, exactly as the person assignee is in RT-1. A step fact recorded by a crew member under a crew assignment carries
the assignment id as in RT-1; the member is in the doer set of that attempt and in the assignee set.

## 3. Route acts

### 3.1 Adoption pins (closes Q5 and the DEFERRED row "package adoption by scope")
`CreateTraveler` and `ReconfigureTraveler` resolve a route through the project's **adopted** version of its package
(the schema registry's adoption pins, `tl_mod_schemareg/handlers/adoption.py`), not through the registry alone. A
package the project has not adopted is refused with the text of an unknown route. The command no longer names a
package version: it names the package name, route id and route version, and the adopted package version must carry
that route with that hash (a different hash is `MSG_ROUTE_CHANGED`, as today). The demo seed adopts
`co.acme.routes@1.0.0` for P123 (a seed change, no fixture change). Owner question RQ-A3.

### 3.2 `ReconfigureTraveler` (ADR-0040 d7, d15)
- **Preview first.** `reconfigure_preview(conn, viewer, traveler, target)` is a pure read: target = the adopted route
  version (same route id) and the subject's current `when` values from the subject registry reader (P2-QUAL U0).
  It returns the delta: `added` (step keys in the new configuration and not in the old), `voided` (keys in the old,
  excluded or absent now, with the reason of each), `kept` (keys present in both; a not-yet-recorded step takes the new
  version's definition), `kept_worked` (keys the new configuration drops but that have a fact, a confirmation, a hold,
  a waiver or an inspection result: **never voided by reconfigure**; a person refuses, waives or leaves them), and a
  `delta_hash` over the old pin, the new pin, the inputs and the three lists.
- **Act.** `ReconfigureTraveler {traveler, delta_hash, reason}` recomputes the delta in the unit of work and refuses
  when its hash differs ("the traveler changed; preview again"). It writes `Traveler.Reconfigured {from (route id,
  version, hash), to, inputs, added, voided with reasons, kept_worked, reason}` and nothing else changes in place.
  An added gate step plans and links its inspection in the same unit, only when the actor also holds
  `quality.inspection.plan` (ADR-0040 d11, RT-1 D17 nested run); a voided gate step's planned inspection is cancelled
  in the same unit through the inspection's own cancel command with the actor's words (refused, all or nothing, when
  the actor lacks them or when the inspection has a result).
- **Word.** New `route.traveler.reconfigure`, table word `controller` (ADR-0040 d12 named `route.traveler.create`, a
  `user` word; but voiding demanded steps by changing inputs would be a waiver by another door). Online only, not
  queueable. Refused in a Void, Closed or Complete traveler; refused on a traveler whose subject names a subject
  (issue travelers: quality owns their life, ADR-0051 d10).
- **Due read.** `reconfiguration_due(conn, viewer, scope)`: travelers whose pinned version is older than the adopted
  one or whose pinned inputs differ from the subject's current values; computed on read, batched per page (RT-1 D24:
  at most 5 statements), viewer-filtered before counting. The technical register's `Item.ReconfigFlagged` stays its own
  audit fact; its "reconfiguration due" list may read this view instead of the flag (relay to the register; its clause
  7 needs only the act).

### 3.3 `SetTravelerLocation`
A fact (`Traveler.LocationSet {work_area?, location_ref?, at}`), word `route.step.record`, queueable later (ADR-0040 d16
lists it), online in RT-2a. It changes no readiness. The location is shown on the traveler and its card.

### 3.4 ConfirmStep on a step under an open assignment (closes RT-1 S6 F3)
`ConfirmStep` and `RefuseStep` refuse a step whose current attempt is on an assignment line that is Offered, Countered,
Accepted, On the way, On site or Done, with the fixed text "this step is on an assignment; confirm the assignment".
`route` cannot import `assign` (assign depends on route, RT-1 D18), so route declares an entry-point group
`throughline.route.confirm_guards`: a pure read `(conn, traveler_ids, step_keys) -> {(traveler, step): reason}`; assign
registers one over `cur_assign_assignment_line`. It is separate from ADR-0051 d4 ready blockers on purpose: a done step
is not "not ready", and a ready blocker would change the step's shown state. ADR-0070 d5.

### 3.5 Waive and hold on the surfaces
U0 builds `WaiveStep`; RT-1 built `HoldStep` and `LiftHold` without a web form. RT-2a adds the traveler page forms
(waive with reason, hold, lift) and the CLI verbs, through `run_command`, CSRF on every POST, ids from the server's
reads. A waived step shows `waived`, a held one `held` (projection states already exist, ADR-0040 d10).

## 4. Agents, delegation reopened (DEFERRED rows D19 and D27)

### 4.1 Reads
The four reads `list_travelers`, `get_traveler`, `list_assignments`, `get_assignment` (T0a routes) open to agents that
hold `route.view` or `assign.view` (the owner principle of 2026-12-11: same word, same read; the viewer filter is the
only cap), at the lowest clearance, never named. `my_work_today` stays closed to agents (an agent has no work).
New reads of this increment (crews, reliability, reconfiguration due, open lines per step) open the same way.
MCP read tools of the same names plus `list_crews`, `get_crew`; each in `MCP_ACTIONS` (an owner APPROVALS line).

### 4.2 Proposals: what an agent may propose
| Command | Proposable (MCP tool) | Delegation mark | Why |
|---|---|---|---|
| `CreateTraveler` | yes, `propose_traveler` | `eligible` | Creates demanded work, signs nothing; a gate route also needs `quality.inspection.plan`, which a policy actor never holds, so a gate route by policy fails safe |
| `RecordStep` | yes, `propose_step_record` (from a photo or text) | `excluded:reserved` | A fact attests work: a person accepts it and so joins the doer set (RT-1 d12); never by policy |
| `SetTravelerLocation` | yes, `propose_traveler_location` | `eligible` | A low-risk fact |
| `ReconfigureTraveler` | yes, `propose_reconfigure` (carries the preview's `delta_hash`) | `excluded:reserved` | `controller` word (ADR-0029 d7 item 8) |
| `OfferAssignment` | yes, `propose_assignment_offer` | `eligible` | An offer binds nobody until the assignee accepts, and a person confirms |
| every other route, assign and crew command | no | `excluded:reserved` (crew commands `excluded:access`: membership decides who accepts for a crew) | signing, a person's own promise or report, or a controller act |

Who accepts a proposal: a person who holds the command's word and the module `user` word on the scope; never the agent;
for `RecordStep`, the accepting person is stamped `recorded_by` and the agent is the proposer, both in the doer set,
so neither can confirm. `OfferAssignment` refuses an assignee that is an agent or a sim account, and a crew whose
members include one (impossible by 2.1, tested anyway). Proposals count in the agent queue cap (P2-X2).

### 4.3 Shadow mode
ADR-0029 is accepted, not built: no policy record, evaluator or service actor exists. RT-2a sets the marks of 4.2 and
adds the test ADR-0040 d17 asks for: it walks the proposable list and the `eligible` list of every module and fails if
either names a never-delegable command (confirm, refuse, lift, waive, add, void, reconfigure, every assignment act
but offer, every crew act). When the ADR-0029 build lands, a policy on an `eligible` route or assign command starts in
`shadow` (ADR-0029 d3), and its exit is the owner's (d8). Nothing in RT-2a accepts by policy.

## 5. The RT-1 follow-ups (`DEFERRED.md`, "P2-RT1 follow-ups")

| Row | Decision | Unit |
|---|---|---|
| Agent propose tools (D19) | Section 4 | U4 |
| 72 h window for `RecordStep` photo evidence (D21) | `RecordStep` joins `photo_window.WINDOWED`: with at least one upload, the late window is the 168 h setting; without, 72 h; `done_at` is still a claim checked against receipt (ADR-0040 d14). One-line set change; P2-QUAL U3d renames a member of the same set: merge order named in the plan | U5 |
| Package adoption by scope (Q5) | Section 3.1 | U3 |
| Evidence ids on privileged travelers | Stays fail-closed; moves to the register's U3a (the piece that gives travelers a class) | none |
| Assignment scan card (D28) | Stays deferred: code, assignment, traveler, item is three hops; waits for ADR-0041 option C (HSQL-S2). Crew assignments change nothing | none |
| Reads closed to agents (D27) | Section 4.1 | U4 |
| Web capture of step evidence (D32) | `StepRow` gains `evidence` (form code, version, minimum photos; additive view field); the web record form lists the viewer's readable submissions of that form code on this traveler and takes photo uploads; `RecordStep` claims the upload ids in its own unit of work (the `photo_attach` hooks of the create route; no generic `AttachFile` on a traveler, Sec-4 holds) | U5 |
| ConfirmStep under an open assignment (F3) | Section 3.4 | U3 |
| Scope-item `created` card of a restricted item | Not RT-2a: no awp record has a class (RT-1 D22); moves to the awp class piece | none |
| Offer page filter (D39) | assign view `open_lines_by_step(conn, viewer, traveler_ids)`, a GET route and a `WebReadClient` method; the offer page lists only ready steps on no open line | U2 (read), T2b (page) |
| Revision draft may change `form_code` | `EditFormTemplate` on a template whose version is above 1 refuses a changed `form_code` with a fixed text | T5 |
| Photo upload from a form draft or traveler (D44) | Traveler: by the `RecordStep` claim above. Form draft: a forms-module change (a photo answer on a draft); not RT-2a, row moved to the next forms piece | U5 (traveler) |
| `Inspection.Planned` without `record_id` | P2-QUAL fixes it (ticket t1, wave 1); RT-2a's demo relies on it only for the feed card of an added gate | none |
| Hidden-SQL headroom | RT-2a adds no `SUBJECT_LINKS` row (2.1); every unit report prints the spare | all |

## 6. Confidentiality, designed in (test runs deferred to the pre-live checklist)

Hop table (unchanged depth; nothing in RT-2a adds a row):

| Record | Chain | Hops | Governs |
|---|---|---|---|
| `assign.Assignment` with step lines (any assignee kind) | assignment, traveler, scope item | 2 | scope item |
| `assign.Assignment` of plain work lines | itself | 0 | lowest class |
| `assign.Crew` | itself | 0 | lowest class |
| `Traveler.Reconfigured`, `Traveler.LocationSet` | events of the traveler | 1 | scope item |
| a crew's assignments, reliability counts, reconfiguration-due list | reads over the above | n/a | filtered before counting and limit |

Hidden equals missing, as wording every unit inherits: a hidden traveler, assignment, crew assignment line or party
answers on every route, MCP tool, propose tool, web page, CLI verb, feed card and report exactly as a never-made id
(same text, same status); a count or a page total never includes it; a refusal text names no hidden key. New events
with `feed_policy: none` get a `POLICY_EVENT_TYPES` row (L-P2-RT1-3). Walks are written with each piece (five readers:
two internal clearances, a restricted-named account, an agent, an outside reader with no grant); they run before the
first deployment (DEFERRED pre-live rows). A piece that edits `tl_core/confidentiality.py` runs `tests/confidentiality`
once on sqlite (process-v3 section 9); RT-2a plans none.

## 7. The message-routing rename (separate unit P2-RN)
Not in RT-2a. The inventory is `specs/route-assignment.md` section 3 (checked at `51ba75064`; re-check before the
unit). RN-S: the `DomainRouting` schema key, its four fixtures, `domains.py`, `just gen`; a schema-labelled piece with
the owner's schema gate. RN-t: docs and comments, one lite ticket. It shares no file with RT-2a and runs in any free
slot; it must merge before the field channel uses the word "routing" in a user-facing text (P2-FIELD).

## 8. Owner questions (defaults apply if unanswered)
Listed in the plan, `docs/tickets/P2-RT2A/README.md`, "Owner questions" (RQ-A1 to RQ-A8).

## 9. Risks and what not to build
- Not built: nested assignments, a party's own sign-in, text codes (RT-2b); `on_reject`, Strict, `labour` and
  qualifications (RT-3); company-wide crews and rosters with hours; any automatic Missed; the assignment scan card;
  a policy accept; the fold-in of work orders and week commitments (FI-WO, FI-WK follow RT-2a).
- Risk: three increments edit the route module at once (P2-QUAL U0 and U2a, register U3a, RT-2a). Mitigation in the
  plan: U0 merged first to a shared base; RT-2a's route files named per unit; never two of them in one wave on one file.
- Risk: the assignee set over crew spans is read wrong and a member confirms own crew's work. Mitigation: read from the
  crew's events at confirm time, never the current projection alone; a mutant on the span edge; Sec-2.
- Risk: reconfigure as a back door to waive. Mitigation: controller word, worked steps never voided, a preview hash.
- Risk: a delegation mark `eligible` reaches a signing command by a later edit. Mitigation: the walk test of 4.3 and
  the permission-pin class of the approval matrix (OWNER).
