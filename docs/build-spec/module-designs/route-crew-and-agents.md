# Route and Assignment, second increment (RT-2a): crews, more states, route acts, agents, the RT-1 follow-ups

Purpose: the design from which the increment plan `docs/tickets/P2-RT2A/README.md` and ADR-0070 (proposed) are cut.
Status: design v0.2, 2026-12-19, proposed; revised after the plan check (GO AFTER FIXES, F1 to F14, answered in the
README under `## Plan check`). No code here.
Contract it extends: ADR-0040 (accepted), amended by ADR-0051 (proposed; quality). Brief §5.2, §11.3, §18.12, §25.5.

Inputs read: ADR-0040, ADR-0051, ADR-0029 (delegation), ADR-0027 (agent-first layer); `specs/route-memo.md`,
`specs/dispatch-memo.md`, `specs/route-assignment.md` (RT-2a row, Sec rows, rename inventory section 3); report
`docs/reports/P2-RT1.md`; `docs/tickets/P2-RT1/STATE.md` (D19, D21, D27, D28, D32, D39, D44, TRAPS) and `README.md`;
`DEFERRED.md` "P2-RT1 follow-ups" and the pre-live checklist; `LEARNINGS.md` L-P2-RT1-1 to -9; `process-v3.md`
(section 9: confidentiality test RUNS deferred, design kept); `docs/tickets/P2-QUAL/README.md` (pieces U0, U2a, t1);
`module-designs/technical-register.md` (sections 1.5, 3.2, demo clause 7); the module-acceleration study (scratch).
Facts read in the tree at `1e2311583`: `schema/modules/assign/assignment.yaml` (`AssigneeKind` = `person` only),
`schema/fixtures/workflows/assign-assignment.yaml` (five states), `tl_mod_route/module.py` (six commands, all
`excluded:reserved`), `tl_mod_route/handlers/confirm.py` (`_is_assignee`: `a.assignee_id = :actor`, only Cancelled
excluded), `handlers/step.py` (`_ASSIGNED_SQL`: `a.assignee_id = :actor`, state Accepted; `_field_time`: 72 h),
`tl_mod_assign/handlers/offer.py` (`MSG_UNKNOWN_ASSIGNEE` "no such account"), `tl_core/confidentiality.py`
(`SUBJECT_LINKS` 22 rows, `_HOPS = 2`), `tl_core/files/photo_window.py` (`BASE_HOURS = 72`, `WINDOWED`,
`late_window_hours`), `tl_mod_route/route_source.py` (registry only, no adoption pin), `schema/settings/access-words.yaml`
(ten words). No `core.DelegationPolicy` exists: ADR-0029 is accepted and not built.

## 0. The answer in one paragraph

RT-2a makes the Assignment usable at site scale and opens the module to agents for reading and proposing, without a
new confidentiality hop. A **crew** is a small record `assign.Crew` (members and foreman by date) that is its own
subject at the lowest class, so it costs no `SUBJECT_LINKS` row. An assignment may name a person or a crew; the
**assignee set** (the person, or every member and foreman of the crew on any day of the window) may never confirm,
and only it may record step facts under the assignment. The assignment gains Declined, Countered, On the way, On site
and Missed (marked by the offerer or a confirmer, never a job), and reassignment is a new offer naming
`reassigned_from`. Route steps get **step guards**: a fail-closed group through which `assign` decides who may record
or confirm a step that is or was on an assignment line, so route never matches `assignee_id = actor` again. The route
gains **reconfigure** (a previewed delta under a controller word, covering changed definitions, earned percent before
and after and open assignment lines, never touching worked steps) and **location**. Agents read travelers,
assignments and crews at the lowest clearance and **propose** five commands; a person with the word accepts; every
route and assign command stays `excluded:reserved` until the ADR-0029 build. The web records a step with its form
evidence and photos. Party assignees, reliability, crew web pages and waive and hold forms are cut to later work.

## 1. What RT-2a takes, what others take, what stays out

| Item | Owner | Where |
|---|---|---|
| Route subject registry, a traveler never a subject; `applies_to.subtype`; `WaiveStep`, `AddStep`, `VoidTraveler` | P2-QUAL **U0** | ADR-0051 d1, d2, d8 |
| `sign` key (module words), ready blockers, refusals of assignment lines and codes on issue travelers | P2-QUAL **U2a** | ADR-0051 d3, d4, d6 |
| `Inspection.Planned` without `record_id` (DEFERRED row) | P2-QUAL **t1** | P2-QUAL README |
| `cur_route_traveler.class` (the traveler as a confidentiality source) | technical register **U3a** | ADR-0043, register design 2.5 |
| Crew record, crew assignee, Declined, Countered, On the way, On site, Missed, reassign | **RT-2a** | section 2 |
| Step guards (record and confirm) | **RT-2a** | section 3.4 |
| `ReconfigureTraveler` (with its preview and due read), `SetTravelerLocation` | **RT-2a** | sections 3.2, 3.3 |
| One shared `resolve_adopted_route` (adoption pins) | **RT-2a**, merged last, with the callers in other increments | section 3.1 |
| Agent reads, MCP read tools, propose tools, the never-delegable walk | **RT-2a** | section 4 |
| RT-1 follow-ups listed in section 5 as RT-2a | **RT-2a** | section 5 |
| Party assignee and the internal recorder of a party's acts | **cut to RT-2b** (plan check F12) | ADR-0070 amends the ADR-0040 d22 staging |
| Reliability and weekly PPC from assignments | **cut to FI-WK**; controller-only and closed to agents when built (F9, F12) | section 2.4 |
| Web crew pages; web waive, hold and lift forms | **cut** (CLI for crews in RT-2a) (F12) | sections 2.1, 3.5 |
| Delegation marks `eligible` | **cut** until the ADR-0029 build (F4) | section 4.3 |
| `on_reject` turned on | **RT-3** (unchanged; the register design's "when RT-2a turns that key on" is corrected to RT-3, relayed) | ADR-0040 d6, d13 |
| Nested assignments, a party's sign-in, text codes | **RT-2b** | ADR-0040 d18, d22 |
| Message-routing rename | **separate unit P2-RN** | section 7 |

ADR-0040 d17 lets an agent propose `AddStep` from `on_reject`; ADR-0051 d8 makes `AddStep` never proposable. The later
ADR wins: RT-2a proposes no `AddStep`.

## 2. Crews, assignees and the assignment's life

### 2.1 The crew record
`assign.Crew`, key allocated (`P123-CRW-0001`, numbering pattern `CRW`), project scope, offline class `none`.

| Field | Rule |
|---|---|
| `name` | 1 to 80 characters, unique among live crews of the scope (refused with one text) |
| `trade` | optional, 1 to 40 characters (free text until the `labour` key of RT-3 needs codes) |
| members | projection `cur_assign_crew_member` (crew id, account id, `from`, `to` nullable), one row per membership span |
| foreman | projection `cur_assign_crew_foreman` (crew id, account id, `from`, `to`); at most one foreman per day; the foreman is a member on those days |
| status | Active, Disbanded (workflow file `assign-crew.yaml`; Disbanded is final) |

Events (catalog under `assign`): `Crew.Formed`, `Crew.MemberAdded {account_id, from}`, `Crew.MemberEnded {account_id, to}`,
`Crew.ForemanSet {account_id, from}`, `Crew.Disbanded`. All acts, online only, word `assign.crew.manage` (new, table
word `controller`). A member is a person account (an `agent:` or `sim` account is refused at add with
`MSG_UNKNOWN_ASSIGNEE`, as an offer refuses one today). A span never starts or ends before the server date (a
correction is a new span with a reason), so "who was in the crew on that day" is a stable query. Crews are read and
managed through the CLI and the JSON reads in RT-2a; web crew pages are cut (F12).

**Disband never refuses because of assignments** (F9): a refusal that counted open assignments would tell a reader of
hidden ones. Disbanding ends every span at the server date; assignments to the crew stay as they are; their assignee
set is still read from the spans that covered the window; a disbanded crew cannot receive a new offer, and no account
can accept, report or record for it after the disband day (refused as an assignee that does not exist).

**Confidentiality.** A crew names no subject and declares no `ConfidentialSource`: it is its own subject at the lowest
class (as an assignment of plain work lines is, RT-1 S4). It adds **no `SUBJECT_LINKS` row** and no hidden-SQL bytes.
The crew read shows members and foreman only; the crew's assignments are read through the assignment views under the
viewer filter, so a hidden assignment is absent, uncounted and unmentioned (ADR-0016).

### 2.2 Assignees
`AssigneeKind` gains `crew` (a crew id of the same scope). `party` is cut to RT-2b (F12): no internal recorder of a
company's promise is built.

| Kind | Accepts, declines, counters | Reports on the way, on site, done; records step facts under it | **Assignee set** (never confirms) |
|---|---|---|---|
| person | the person | the person | the person |
| crew | the crew's foreman on the day of the act | the foreman or any member on the day of the act | every account that was a member or foreman on any day of the window, read from the crew's **events** at the time of the check, never from the current projection |

The offer checks, as the viewer of each account in the assignee set on the offer day, that every line's traveler is
readable; otherwise it is refused with **`MSG_UNKNOWN_ASSIGNEE`** ("no such account"), the text an unknown assignee
gets today, so the refusal tells nothing about any member's clearance (F9). An account added later who cannot read a
line does not see it (my-work runs as that account's viewer).

### 2.3 States and moves (workflow `assign-assignment.yaml` version 2 replaces version 1: ADR-0034, nothing deployed)
Offered, Accepted, Declined, Countered, On the way, On site, Done, Confirmed, Missed, Cancelled.

| Move | From | To | Command | Who (beyond the word) |
|---|---|---|---|---|
| accept | Offered | Accepted | `AcceptAssignment` (exists) | acceptor of 2.2 |
| decline | Offered, Countered | Declined (final) | `DeclineAssignment {reason}` | acceptor |
| counter | Offered | Countered | `CounterAssignment {window_start, window_end, shift?, reason}` | acceptor |
| answer counter | Countered | Accepted (countered window) or Offered (original window) | `AnswerCounter {accept: bool}` | the offerer or a holder of `assign.confirm`, not in the assignee set |
| on the way | Accepted | On the way | `MarkOnTheWay` | reporter of 2.2; guard `no_open_blocking_constraints` phase `start` (a constraint may be raised on an assignment) |
| on site | Accepted, On the way | On site | `MarkOnSite` | reporter |
| done | Accepted, On the way, On site | Done | `MarkAssignmentDone` (exists) | reporter; **proof** (F14): every step line has at least one `Step.Recorded` fact of its current attempt citing this assignment whose `recorded_by` is in the assignee set (RT-1 asked the reporter's own fact; for a crew any member's fact counts, an outsider's never) |
| confirm | Done | Confirmed | `ConfirmAssignment` (exists) | RT-1 rules, with the assignee set of 2.2 in place of `assignee_id` |
| missed | Accepted, On the way, On site | Missed (final) | `MarkMissed {reason}` | **the offerer or a holder of `assign.confirm`** (as `CancelAssignment`), not in the assignee set, only when the server date is after `window_end` (F3) |
| cancel | Offered, Countered, Accepted, On the way | Cancelled (final) | `CancelAssignment` (exists) | as RT-1 |

No job, rule or agent writes Missed (RQ4, owner default kept). The list and my-work show an overdue Accepted line as
"overdue", a read, not a state. **Reassign** is a new offer: `OfferAssignment` gains an optional `reassigned_from`
naming a Declined, Missed or Cancelled assignment of the same scope that the offerer can read (a hidden or unknown one
answers as missing); lines are not copied; the line check refuses a step already on an open line
(`MSG_STEP_ON_ASSIGNMENT`). Lines stay frozen after the offer; a counter changes the window only.

### 2.4 Reliability (cut to FI-WK)
Kept over promised per assignee and period remains the measure (ADR-0040 d23). It is not built in RT-2a (F12). When
FI-WK builds it: a controller-only read (`assign.confirm`), closed to agents, counted after the viewer filter (F9).

### 2.5 The doer rule, extended
Unchanged: the doer set of a step attempt is every `recorded_by` of its facts, each fact's proposer and the channel
sender, read from the ledger. Added: the assignee set of **every** assignment that ever held a line for that step
attempt, except one Declined without being accepted, is refused at `ConfirmStep`, `RefuseStep` and
`ConfirmAssignment`, whatever the assignment's state now (Missed and Cancelled included: they may have done work).

## 3. Route acts

### 3.1 Adoption pins: one shared resolver, merged last (F8)
One function, `resolve_adopted_route(conn, scope, package_name, route_id, route_version)`, in the route module, reads
the project's adopted package version (schema registry adoption pins, `tl_mod_schemareg/handlers/adoption.py`) and
returns the route only if that version carries the route with the pinned hash; a package the project has not adopted
answers as an unknown route. Every caller uses it: route `CreateTraveler` and `ReconfigureTraveler`, quality
`RaiseIssue` (P2-QUAL U1a), register `CreateTravelers` (P2-REGISTER), and the seeds, each of which adopts what it uses.
The command bodies lose the package version: an **intended OpenAPI and command-body compatibility break**, sent to the
orchestrator (and to the owner as a baseline break), not "only adds paths". The unit (U3a in the plan) is cut last,
after those callers are on its base, and changes them in the same merge. Until it merges, routes resolve through the
registry as in RT-1, and `ReconfigureTraveler` names its target version explicitly.

### 3.2 `ReconfigureTraveler` (ADR-0040 d7, d15; F2)
- **Preview.** `reconfigure_preview(conn, viewer, traveler, target_version)` is a pure read over the target route
  version and the subject's current `when` values (P2-QUAL U0 registry reader). It returns:
  - `added`: step keys in the new configuration and not in the old;
  - `voided`: keys in the old, excluded or absent now, with the reason of each, that have no work and no open line;
  - `changed`: keys present in both whose definition differs (evidence, quantity, credit weight, inspection, `after`,
    gate), each with before and after; a step with work keeps its attempt's old definition, a step without takes the
    new one;
  - `kept_worked`: keys the new configuration drops or changes that have a fact, a confirmation, a hold, a waiver, an
    inspection result, **or a line on an open assignment** (Offered to Done); never voided or redefined by reconfigure;
  - `earned_before`, `earned_after`: the traveler's credit percent and the IWP's earned percent under the old and the
    new pin (the S5 source rules: confirmed steps only, denominator = included credited steps);
  - `delta_hash` over the old pin, the new pin, the inputs and all of the above.
- **Act.** `ReconfigureTraveler {traveler, target_version, delta_hash, reason}` recomputes the preview in the unit of
  work and refuses when the hash differs ("the traveler changed; preview again"). It writes
  `Traveler.Reconfigured {from, to, inputs, added, voided, changed, kept_worked, earned_before, earned_after, reason}`.
  An added gate step plans and links its inspection in the same unit only when the actor also holds
  `quality.inspection.plan` (RT-1 D17 nested run); a voided gate step's planned inspection is cancelled in the unit
  through the inspection's own command and the actor's words (all or nothing).
- **Word.** New `route.traveler.reconfigure` (`controller`). Online only. Refused on a Void, Closed or Complete
  traveler and on a traveler whose subject names a subject (issue travelers, ADR-0051 d10).
- **Due read** `reconfiguration_due(conn, viewer, scope)`: travelers whose pinned version is older than the newest
  resolvable one, or whose pinned inputs differ from the subject's current values; batched per page (RT-1 D24),
  filtered before counting. The technical register may read it for its "reconfiguration due" list (relay).

### 3.3 `SetTravelerLocation`
A fact (`Traveler.LocationSet {work_area?, location_ref?, at}`), word `route.step.record`, online in RT-2a (queueable
when the outbox exists, ADR-0040 d16). It changes no readiness.

### 3.4 Step guards (F1, F5, F6)
Route today matches `a.assignee_id = :actor` in two places (`confirm.py` `_is_assignee`, `step.py` `_ASSIGNED_SQL`), so a
crew member would pass both. Both are replaced by **step guards**: route declares the entry-point group
`throughline.route.step_guards`; a guard is a pure read `(conn, actor, phase, items) -> {item: reason}` with phase
`record` (RecordStep citing an assignment) or `confirm` (ConfirmStep, RefuseStep). Assign registers one guard:
- `record`: refused unless the cited assignment is Accepted, On the way or On site, holds a line for the step, and the
  actor is in its assignee set on the day of the fact (RT-1 text `MSG_ASSIGNMENT_MISMATCH`);
- `confirm`: refused when the step's current attempt is on an open line (Offered to Done: "this step is on an
  assignment; confirm the assignment"), or when the actor is in the assignee set of any assignment of 2.5.

The group **fails closed**: a guard may only refuse; an exception raised by a guard refuses with a fixed text and rolls
the unit back; route refuses every guarded command when the installed `assign` module's entry point is missing or
fails to load (a test proves assign registers one; a test with it unloaded proves the refusal); a guard receives a
read-only connection (a write raises). The interface lands in the route spine (plan U1b), which keeps the RT-1 SQL as
a test fixture only; assign's guard lands in U2. It is separate from ADR-0051 d4 ready blockers: a guard changes only
who may record or confirm, never a step's shown state.

### 3.5 Waive and hold forms (cut)
U0 builds `WaiveStep`; RT-1 built `HoldStep` and `LiftHold` with no web form. Web forms for them are cut from RT-2a
(F12); the CLI and the commands are the path. States `waived` and `held` already show on the traveler page.

## 4. Agents (DEFERRED rows D19 and D27)

### 4.1 Reads
`list_travelers`, `get_traveler`, `list_assignments`, `get_assignment` (RT-1 T0a routes) and the new crew list and
detail open to agents holding the view word, at the lowest clearance, never named (owner principle 2026-12-11: same
word, same read). `my_work_today`, `reconfiguration_due`, `open_lines_by_step` and the preview stay closed to agents
(`AGENT_MAY_NOT` rows, F13). MCP read tools: `list_travelers`, `get_traveler`, `list_assignments`, `get_assignment`,
`list_crews`, `get_crew`, each in `MCP_ACTIONS` (an owner APPROVALS line).

### 4.2 Proposals
| Command | MCP propose tool | Delegation mark |
|---|---|---|
| `CreateTraveler` | `propose_traveler` | `excluded:reserved` |
| `RecordStep` (from a photo or text) | `propose_step_record` | `excluded:reserved` |
| `SetTravelerLocation` | `propose_traveler_location` | `excluded:reserved` |
| `ReconfigureTraveler` (carries the preview's `delta_hash`) | `propose_reconfigure` | `excluded:reserved` |
| `OfferAssignment` | `propose_assignment_offer` | `excluded:reserved` |
| every other route, assign and crew command | none | `excluded:reserved` |

A person who holds the command's word and the module `user` word accepts; never the agent. For `RecordStep` the
accepting person is stamped `recorded_by` and the agent is the proposer: both join the doer set. A proposed
`RecordStep` citing an assignment passes the `record` guard only if the accepting person is in its assignee set.
`OfferAssignment` refuses an agent or sim assignee and a crew can hold none (2.1). Proposals count in the queue cap.

### 4.3 Delegation (F4)
ADR-0029 is accepted, not built. Every route and assign command stays `excluded:reserved` until that build lands:
marking `CreateTraveler` eligible would let a policy flip a scope item from manual credit to route credit (the first
credit source wins, RT-1 D11), and no clause needs it. RT-2a adds the test ADR-0040 d17 asks for: it walks every
module's proposable list and `eligible` list against a closed never-delegable list (confirm, refuse, lift, waive, add,
void, reconfigure, every assignment act but offer, every crew act) and fails on any overlap. Which commands become
`eligible` is an owner question for the ADR-0029 build, asked then.

## 5. The RT-1 follow-ups (`DEFERRED.md`, "P2-RT1 follow-ups")

| Row | Decision | Unit |
|---|---|---|
| Agent propose tools (D19) | Section 4 | U4, T1 |
| 72 h window for `RecordStep` photo evidence (D21) | **Online half** (F7): `RecordStep` with at least one upload uses `late_window_hours(conn, "RecordStep")` (`RecordStep` added to `WINDOWED`) in place of the hard-coded 72 h of `_field_time`; it counts only uploads the actor made, received inside that window and claimed by no record, so a dummy upload cannot widen a claim; without an upload, 72 h. The **offline half** (queued `RecordStep` with `captured_at`) stays a DEFERRED row until the outbox exists | U5 |
| Package adoption by scope (Q5) | Section 3.1 | U3a |
| Evidence ids on privileged travelers | Stays fail-closed; moves to register U3a (travelers get a class) | none |
| Assignment scan card (D28) | Stays deferred (three hops; ADR-0041 option C) | none |
| Reads closed to agents (D27) | Section 4.1 | U4, T1 |
| Web capture of step evidence (D32) | `StepRow` gains `evidence` (form code, version, minimum photos; additive); the web record form lists the viewer's readable submissions of that code on this traveler and takes photo uploads; `RecordStep` claims the upload ids in its own unit (the create route's `photo_attach` hooks; no generic `AttachFile` on a traveler, Sec-4 holds) | U5 |
| ConfirmStep under an open assignment (RT-1 S6 F3) | Section 3.4 | U1b (interface), U2 (guard) |
| Scope-item `created` card of a restricted item | Not RT-2a: no awp record has a class; moves to the awp class piece | none |
| Offer page filter (D39) | assign view `open_lines_by_step`, a GET route (closed to agents), a `WebReadClient` method; the offer page lists only ready steps on no open line | U2, T2c |
| Revision draft may change `form_code` | `EditFormTemplate` above version 1 refuses a changed `form_code` (fixed text) | T5 |
| Photo upload from a form draft or traveler (D44) | Traveler: the `RecordStep` claim. Form draft: forms-module work, row moved to the next forms piece | U5 |
| `Inspection.Planned` without `record_id` | P2-QUAL fixes it (ticket t1), a precondition of RT-2a | none |
| Hidden-SQL headroom | No `SUBJECT_LINKS` row (2.1); every unit report prints the spare | all |

## 6. Confidentiality, designed in (test runs deferred to the pre-live checklist)

| Record | Chain | Hops | Governs |
|---|---|---|---|
| `assign.Assignment` with step lines (person or crew) | assignment, traveler, scope item | 2 | scope item |
| `assign.Assignment` of plain work lines | itself | 0 | lowest class |
| `assign.Crew` | itself | 0 | lowest class |
| `Traveler.Reconfigured`, `Traveler.LocationSet` | events of the traveler | 1 | scope item |
| a crew's assignment list, the reconfiguration-due list, open lines per step, the preview | reads over the above | n/a | filtered before counting and limit |

Hidden equals missing, as wording every unit inherits: a hidden traveler, assignment or line answers on every route,
MCP tool, propose tool, web page, CLI verb, feed card and report exactly as a never-made id; a count never includes it;
a refusal names no hidden key and tells nothing of another account's clearance (`MSG_UNKNOWN_ASSIGNEE`, F9); Disband
never refuses on assignments (F9). Step guards read with a read-only connection and fail closed (3.4). New events with
`feed_policy: none` get a `POLICY_EVENT_TYPES` row (L-P2-RT1-3). Walks are written with each unit (five readers); they
run before the first deployment (DEFERRED pre-live rows). RT-2a plans no edit of `tl_core/confidentiality.py`.

## 7. The message-routing rename (separate unit P2-RN)
Not in RT-2a. Inventory: `specs/route-assignment.md` section 3 (taken at `51ba75064`; re-check first). RN-S: the
`DomainRouting` key, its four fixtures, `domains.py`, `just gen`; a schema-labelled piece under the owner's schema gate.
RN-t: docs and comments, one lite ticket. No file shared with RT-2a; merges before the field channel puts "routing" in a
user-facing text.

## 8. Owner questions
In the plan, `docs/tickets/P2-RT2A/README.md`, "Owner questions".

## 9. Risks and what not to build
- Not built: party assignees and recorders, nested assignments, text codes (RT-2b); reliability (FI-WK); crew web pages,
  waive and hold forms; `on_reject`, Strict, `labour` (RT-3); company crews and rosters; any automatic Missed; the
  assignment scan card; any `eligible` mark or policy accept; the work-order and week-commitment fold-in.
- Risk: four increments edit route files (P2-QUAL U0 and U2a, register U3a, RT-2a). Mitigation: a merge order and one
  open branch per route file, recorded in STATE (plan, "Waves").
- Risk: the assignee set is read wrong and a crew member confirms own work. Mitigation: read from crew events, a mutant
  at each span edge, Sec-2.
- Risk: a guard fails open (not installed, exception, write). Mitigation: the fail-closed rules of 3.4 and Sec-G.
- Risk: reconfigure as a back door to waive or to move credit. Mitigation: controller word, worked and assigned steps
  never voided or redefined, earned before and after inside the hash.
- Risk: the adoption resolver breaks callers in other increments. Mitigation: one function, merged last with its
  callers, the break named to the orchestrator.
