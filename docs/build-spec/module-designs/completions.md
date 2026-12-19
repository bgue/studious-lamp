# Completions: systems, ITRs as traveler steps, certificates and dossiers as generated reads

Purpose: the design of roadmap row 8 (`docs/build-spec/roadmap-2026-12-10.md`), from which the increment plan
`docs/tickets/P2-COMPLETIONS/README.md` and ADR-0090 (proposed) are cut. Status: design v0.2, 2026-12-19, proposed;
plan check answered (F1 to F15, in the README). Slice 1 is cut to what a demo clause needs (section 8); the
rest of the shape below is marked **slice 2**. No code here. It replaces the record and state lists of
`module-designs/systems-completion.md` (v0.1), which stays the source for users, stories and screen ideas (section 1.3
says what changes). Brief §9 M8, §12, §16 Phase 4 exit, §18.10, §24.4. Rules that bind it: ADR-0040 (Route, Step,
Traveler, Assignment; the doer never confirms own work; evidence by form code), ADR-0050 and ADR-0051 (Issue engine,
route amendments), ADR-0043 and ADR-0044 (technical register), ADR-0016 (hidden equals missing), ADR-0019 decision 8
(bulk export), ADR-0034 (no legacy before first deployment), ADR-0041 (hidden-record statement headroom),
`process-v3.md` (demo first, units not tickets, confidentiality test runs deferred, section 9).

Inputs read: the module designs `systems-completion.md`, `quality-issue-engine.md`, `technical-register.md`,
`inspections.md`, `pressure-testing.md`, `piping.md`, `permits.md`, `route-crew-and-agents.md`; ADR-0031, 0032, 0035 to
0038, 0040, 0041, 0043, 0044, 0050, 0051, 0070; `tl_core/confidentiality.py` (`SUBJECT_LINKS` 22 rows, `_HOPS = 2`,
the alias prefix already `_c`: option A is in); `schema/modules/engineering/tag.yaml`, `tag_class.yaml`
(`itr_templates`, unresolved); the demo generator `dev/seed/demo_project/engineering.py` (project P200, area 200 holds
pumps, motors, vessels, valves and lines as tags); `schema/core/links*.yaml` (`LinkSource`). The generic forms design
`module-designs/site-forms.md` is written in parallel on branch `p2/des-forms`; this design only consumes it.

## 0. The answer in one paragraph

Completions adds **one record type**, `completions.System` (kind `system` or `subsystem`), and nothing else that
holds state. Membership is a `belongs_to` link from a tag (later a register item) to its subsystem, written only by
completions. **An ITR is a step of the tag's completion traveler**: completions declares `engineering.Tag` as a
traveler subject (ADR-0051 d1), the route is chosen by tag class (`applies_to.subtype`), each step's evidence is the
ITR check sheet by form code, the doer records it and someone else confirms it (ADR-0040 d23). **A certificate is a
signed step of the subsystem's turnover traveler** (`mc`, `rfc`, `rfsu`; `handover` on the system): its prerequisites
are ready blockers (ADR-0051 d4) over the members' ITR steps and the open category-A punch (quality `open_issues`), its
signatory holds a completions sign word (ADR-0051 d3), and the snapshot is an attestation hash carried from the
preview and stored on `Step.Confirmed` (the one new route contract, ADR-0090). The certificate page and the handover
dossier are **generated reads** of route, quality, forms and document data; the dossier export is a CLI bulk export
(ADR-0019 d8). **Zero new `SUBJECT_LINKS` rows and zero new confidentiality source parts**: every chain is at most two
hops and ends at a tag or a system, both at the lowest class.

## 1. What exists and the real gap

### 1.1 Exists (built or accepted)
| Part | State | What completions takes from it |
|---|---|---|
| `engineering.Tag`, `engineering.TagClass` | built (Phase 1); `TagClass.itr_templates` is a JSON list "not resolved" | members of subsystems; the class code picks the ITR route. `itr_templates` stays unused (Q10) |
| Route engine: `CreateTraveler`, `RecordStep`, `ConfirmStep`, `RefuseStep`, `HoldStep`, `LiftHold`, the doer set, evidence by `form_code`, gate inspections, traveler web pages, the traveler QR card | built (P2-RT1, ADR-0040) | the whole ITR life: record, verify, refuse, hold, witness, evidence, history |
| Subject registry, `applies_to.subtype`, `sign` for module words, ready blockers, `WaiveStep`, `AddStep`, `VoidTraveler`, internal acts | designed, accepted with defaults 2026-12-19 (ADR-0051), built by P2-QUAL U0 and U2a | tags and systems as traveler subjects; ITR route per class; certificate sign words; certificate holds |
| Issue engine with punch and deficiency, `open_issues(conn, scope, viewer, ...)` | designed (ADR-0050), built by P2-QUAL U1b and the punch fold stage | punch A and B holds, punch by subsystem, the walkdown |
| Inspections and checklists, hold and witness points | built (P2-INSP) | client witness of an ITR or a certificate step (party `client`, recorded internally, ADR-0040 d27) |
| Forms engine, templates by form code, submissions with their own answer class | built (ADR-0031, P2-FORMS) | ITR check sheets and the certificate walkdown sheet; the definition, publish, mobile and message completion of forms belong to `site-forms.md` |
| Field channel: thread is the log, Tier A code replies record facts, Tier B signed-in links for acts | accepted (ADR-0035 to 0038); notifier and binding building | ITR fact by message where `site-forms.md` allows it; verify and sign only by a signed-in link |
| `ReconfigureTraveler` | designed (P2-RT2A U3b) | a new ITR route version reaches existing tag travelers (later unit, not slice 1) |
| Technical register items, roll-ups, test-package pack item type | designed (ADR-0043; P2-REGISTER); test packages later (register R13) | register items as members, and the `test_packages` hold, in later units |
| Bulk export as a controller CLI act | built pattern (ADR-0019 d8, `tl report techreg` design) | the dossier export |

### 1.2 The gap (what this increment builds)
1. The record `completions.System` (system and subsystem), its keys, three events, its turnover traveler.
2. Membership by link, one subsystem per member.
3. The tag as a traveler subject (a registry declaration and a `when` reader), and `GenerateItrs`.
4. A `completions` package section: phase of each ITR step, and the holds of each certificate step.
5. Ready blockers on turnover steps, and the attestation at confirm (route amendment, ADR-0090 d6).
6. Reads: system tree and log, subsystem detail with progress per phase, ITR log (one row per step), prerequisites,
   certificate page, dossier index and export, burn-down, `tl report completions`.
7. Surfaces: CLI, API read routes, web list and detail and certificate page, terminal log, MCP read and propose tools.

### 1.3 What changes in `systems-completion.md`
| v0.1 record or idea | Becomes |
|---|---|
| `System`, `Subsystem` with a state list | one record type with `kind`; its state is the stage of its turnover traveler (section 3.5) |
| `ITRTemplate` (Draft, Published, Retired) | a route in a company package plus a forms template per check sheet; publish and retire are the registry's and the forms engine's |
| `ITR` (Generated, In progress, Completed, Verified, Void) | a step of the tag's traveler: `not_ready` or `ready`, `done` (completed), `confirmed` (verified), `waived` or `void`; In progress is a saved form draft, author-only (ADR-0032 d6) |
| `Punch` | an Issue of type `punch` (ADR-0050); completions reads it, never writes it |
| `Certificate` (Draft, Prerequisites met, Issued, Superseded) | a `sign` step of the turnover traveler: ready (prerequisites met), done (walkdown recorded), confirmed (issued, with attestation); superseded by a later attempt (`AddStep`) |
| `HandoverDossier` (Building, Complete, Exported) | a generated read; no record and no state; the export is an act that writes a file, not an event |
| Certificate prerequisites by the readiness engine | ready blockers on the turnover steps (ADR-0051 d4); the readiness engine stays for IWPs |
| Auto-generation of ITRs on tag assignment and template change | an explicit `GenerateItrs` (Q6); a template change is a route version reached by `ReconfigureTraveler` (later unit) |

## 2. Data model (schema terms)

### 2.1 Record and tables
`completions.System`, offline class `none` (a configuration record, central only).

| Column (`cur_completions_system`) | Meaning |
|---|---|
| `id`, `scope`, `key` | key is the system or subsystem number as the client gives it (`200`, `200-01`), rule `external`, checked against an optional numbering pattern of the standards edition (no allocation, Q3) |
| `kind` | `system` or `subsystem` (closed enum) |
| `parent_id` | null for a system; the system for a subsystem (one level only; set at create; `EditSystem`, slice 2, may change it while no step of its traveler is confirmed) |
| `title`, `priority`, `rfc_planned`, `rfsu_planned`, `client_cosign` | text, integer 1 to 9, dates, boolean (`client_cosign` drives a `when` in the slice 2 turnover route) |
| `traveler_id` | the turnover traveler, created in the same unit (section 3.5) |
| `stage`, `stage_since` | projection only: the key of the last confirmed certificate step (`defined`, `mc`, `rfc`, `rfsu`, `handover`) and its world time |
| `status` | record status: `Active`, `Void` |
| `last_seq` | this record's own events |

No stored member count, ITR count or percent (the register's rule F1): every aggregate is computed on read with the
hidden filter before it (section 6). The generated child table `cur_completions_itr_step` (rebuildable) holds one row
per ITR step of a tag traveler: `traveler_id`, `tag_id`, `step_key`, `attempt`, `phase`, `form_code`, `state`,
`done_at`, `confirmed_at`, `recorded_by`, `confirmed_by`; it is a filtered copy of `cur_route_traveler_step` with the
phase joined, kept so the ITR log and the burn-down are one statement each (RT-1 D24). Q5 asks whether the reads may
instead join `cur_route_traveler_step` directly (smaller, slower).

### 2.2 Events (module `completions`, schema gate)
| Event | Kind | Payload |
|---|---|---|
| `System.Created` | act | `kind`, `key`, `parent_id`, `title`, `priority`, dates, `client_cosign`, `traveler_id` |
| `System.Edited` (slice 2) | act | changed fields only; `expected_version` |
| `System.Voided` (slice 2) | act | `reason`; voids the turnover traveler in the same unit; refused while a member link is active or a certificate step is confirmed |

Membership uses the core link events (`belongs_to`, link source `module`, ADR-0090 d4). ITRs use the route events.
Certificates use `Step.Confirmed` with the new optional `attest` field (ADR-0090 d6). The dossier writes no event.
Feed cards: `System.Created` and a confirmed certificate step (the route card, naming the system); `System.Edited`
`feed_policy: none`.

### 2.3 The `completions` package section (beside the routes, ADR-0090 d3)
Slice 1 shape (plan check F11: only what a demo clause needs):
```yaml
package: co.acme.completions
version: 1.0.0
kind: company
completions:
  phases:
    - {key: A, label: Construction check,  certificate_step: mc}
    - {key: B, label: Pre-commissioning}
    - {key: C, label: Commissioning}
  itr_steps:                       # route id -> step key -> phase; every step of an ITR route must appear
    itr-pump:  {a-install: A, a-align: A, b-run-in: B, c-performance: C}
    itr-motor: {a-install: A, b-megger: B, b-solo-run: B}
    itr-valve: {a-install: A, b-stroke: B}
  holds:                           # turnover step -> what must be clear before it is ready
    mc: {itr_phases: [A], issues: [A], test_packages: passed}
routes:
  - id: itr-pump
    version: 1
    title: Pump ITRs
    applies_to: {record_type: engineering.Tag, subtype: Pump}
    dial: controlled
    steps:
      - {key: a-install, name: Installation check, evidence: {form: itr-pump-a01, version: 1}}
      - {key: a-align,   name: Alignment check,    evidence: {form: itr-pump-a02, version: 1}}
      - {key: b-run-in,  name: Run-in test, after: [a-install, a-align], evidence: {form: itr-pump-b01, version: 1}}
      - {key: c-performance, name: Performance test, after: [b-run-in], evidence: {form: itr-pump-c01, version: 1}}
  - id: subsystem-turnover
    version: 1
    title: Subsystem turnover
    applies_to: {record_type: completions.System, subtype: subsystem}
    dial: controlled
    steps:
      - {key: mc, name: Mechanical completion, evidence: {form: mc-walkdown, version: 1}, sign: completions.cert.sign}
```
**Slice 2** adds, in version 1.1.0 of the package: phases B and C get `certificate_step` `rfc` and `rfsu`; holds
`rfc: {itr_phases: [A, B], issues: [A]}`, `rfsu: {itr_phases: [A, B, C], issues: [A]}`, `handover: {subsystems_at:
rfsu, issues: [A, B]}`; turnover steps `client-mc` (`when: client_cosign`, a client hold inspection, checklist
`mc-client-acceptance`), `rfc` (gate) and `rfsu`, each signed with `completions.cert.sign`; route `system-handover`
(subtype `system`, step `handover`, `completions.handover.sign`); a client witness inspection on `c-performance`
(checklist `itr-client-witness`).

Publish checks (fixed texts): every step of a route whose `applies_to.record_type` is `engineering.Tag` and which is
named in `itr_steps` has exactly one phase; a `certificate_step` names a step of the turnover route; a hold names only
phases, issue categories `A`, `B`, `C`, `test_packages`, `subsystems_at`; `test_packages` is accepted and evaluates
`n_a` until the register's test-package item type exists. Route keys used are those RT-1 and ADR-0051 turn on
(`after`, `gate`, `when`, `evidence`, `inspection`, `sign`); no credit (completions travelers earn no progress, RT-1 D2).

### 2.4 Commands, access words, agents
Every write is a module command with its own word (README section 3: a controlling act is never a `roles` guard).

| Command | Word (table word) | Delegation | Proposable | Offline |
|---|---|---|---|---|
| `CreateSystem` (creates the turnover traveler internally, ADR-0090 d10) | `completions.system.edit` (user) | `excluded:reserved` | `propose_system` | none |
| `EditSystem` (slice 2) | `completions.system.edit` (user) | `excluded:reserved` | no | none |
| `AssignMembers` (at most 500 per unit; each member read-checked; links with source `module`) | `completions.system.edit` (user) | `excluded:reserved` | `propose_members` | none |
| `RemoveMembers` (retracts the links; ITRs stay with the tag) | `completions.system.edit` (user) | `excluded:reserved` | no | none |
| `VoidSystem` (voids its traveler internally; slice 2) | `completions.system.void` (controller) | `excluded:reserved` | never | none |
| `GenerateItrs` (one traveler per member tag that has none, from the adopted route of its class; at most 500 travelers per run, the rest reported as remaining for the next run) | `route.traveler.create` (user, existing), plus `quality.inspection.plan` when a step has an inspection (ADR-0040 d11) | `excluded:reserved` | no (Q8) | none |
| `RecordStep`, `HoldStep` on an ITR or turnover traveler | `route.step.record`, `route.step.hold` (user, existing) | as RT-1 and RT-2a | `propose_step_record` (RT-2a) | facts only (outbox when built) |
| `ConfirmStep`, `RefuseStep` on an ITR step (verify, reject) | `route.step.confirm` (controller, existing); no sign word (Q2); refused to the doer set incl. the evidence author (3.3) | `excluded:reserved` | never | none |
| `ConfirmStep` on a certificate step (issue and sign) | `route.step.confirm` plus `completions.cert.sign` (slice 2 also `completions.handover.sign`) (ADR-0051 d3), with `attest_hash` | `excluded:reserved` | never | none |
| `AddStep` on a certificate step (re-certify after a change: supersede; slice 2 demo) | `route.step.confirm` (existing) | `excluded:reserved` | never | none |
| `tl completions dossier export` (CLI only, ADR-0019 d8; slice 2) | `completions.dossier.export` (controller) | n/a (read act) | never | n/a |

Reads: word `completions.view` (read). Every read route is open to agent tokens at the lowest class (roadmap owner
answer Q9, 2026-12-11; MCP reads, 2026-12-13), except the dossier export, which has no HTTP or MCP route (Q9).

New words (one table for the owner's system-wide access review):

| Word | Table word | Commands | Agent |
|---|---|---|---|
| `completions.view` | read | every completions read | reads at the lowest class |
| `completions.system.edit` | user | `CreateSystem`, `AssignMembers`, `RemoveMembers` (slice 2 `EditSystem`) | proposes create and members |
| `completions.cert.sign` | controller | sign word on `mc` (slice 2 also `rfc`, `rfsu`) | never |
| `completions.system.void` (slice 2) | controller | `VoidSystem` | never |
| `completions.handover.sign` (slice 2) | controller | sign word on `handover` | never |
| `completions.dossier.export` (slice 2) | controller | the dossier export | never |

Slice 1 adds three words; slice 2 adds three more.

Reused, unchanged: `route.traveler.create`, `route.step.record`, `route.step.hold`, `route.step.confirm`,
`quality.inspection.plan`, `quality.inspection.record` and `.verify` (witness and hold points), `quality.issue.raise`
(punch from a walkdown), `forms.*` for check sheets.

### 2.5 Read paths
`tl_mod_completions/views.py` is the only read layer (RT-1 D3): API GET routes, web pages, CLI, terminal, MCP, the QR
card, the report and the dossier read through it under the viewer. A list is at most 5 statements per page (RT-1
D24); the hidden filter runs before `LIMIT`, before counts and before every aggregate.

| Read | Returns |
|---|---|
| `systems(conn, scope, viewer, filters, page)` | system tree rows: key, kind, title, stage, priority, planned dates, members, ITRs done and verified per phase, punch A and B open, behind-plan flag |
| `system(conn, key, viewer)` | the row plus members (visible only), progress table per phase, punch by category, certificates (section 4), links, timeline |
| `itrs(conn, scope, viewer, filters, page)` | one row per ITR step: ITR number `<tag>/<step key>` (attempt shown when over 1), tag, class, subsystem, phase, check sheet form code, state, recorded by, verified by, dates; filters subsystem, phase, discipline, state, mine |
| `prerequisites(conn, system, step, viewer)` | the hold table of section 3.6: Check, State (`ok`, `blocked`, `n_a`), counts, Resolve via (a filtered log) and the attestation hash of the current support set; counts and hash are `n/a` unless the viewer covers the support set (6.2) |
| `certificate(conn, system, step, viewer)` | section 4.1 |
| `dossier(conn, system, viewer)` (slice 2) | section 4.2 |
| `burn_down(conn, system, viewer, today)` (slice 2) | per week: planned and actual verified ITRs per phase (world time of `Step.Confirmed`, passed-in `today`) |
| `report_rows(...)` | `tl report completions`: one row per ITR step; hidden left out exactly like missing (process-v3 rule 6) |

## 3. How it works

### 3.1 Systems and the boundary
A system groups subsystems; a subsystem is the unit of turnover. A tag belongs to at most one subsystem in a scope
(`AssignMembers` refuses a tag already in another subsystem with `already in subsystem <key>`: a system is at the
lowest class, so naming it discloses nothing). The boundary is the member list plus the boundary drawings, which are
ordinary `references` links from the subsystem to documents (no new relation); a restricted drawing is left out for a
reader who cannot read it, as every link is. A member that moves between subsystems takes its ITR history with it:
the traveler is the tag's, not the subsystem's. Moving a member out of a subsystem whose `mc` is confirmed makes that
certificate's attestation differ (section 4.1 shows "changed since signing" to a covering reader); it is not
refused (Q7).

### 3.2 Membership
`AssignMembers(system, record_ids[])` writes one `belongs_to` link per member, from the member to the subsystem, with
link source `module` (ADR-0090 d4; built once, by completions unit C1b, and consumed by the register). Completions counts only those links, so a `belongs_to` added by the generic
`AddLink` is never a member (the core refuses source `module` from `AddLink`; a test proves both). Slice 1 accepts
`engineering.Tag` members only; register items (`techreg.Item`) are accepted by a later unit once P2-REGISTER is on
the trunk (section 8, unit C7). A member the actor cannot read refuses the whole command with the missing-record text.

### 3.3 An ITR is a step of the tag's traveler
1. Completions declares `engineering.Tag` in the route subject registry (ADR-0051 d1): subtype field `class_code`;
   `when` values `class_code`, `area`, `mnemonic`, `psets.*`; the tag names no subject; its class reader returns the
   lowest class (the route projector reads the subject's class through the registry, owner answer R18). A module may
   declare a type it does not own; one declarer per type, refused at load (ADR-0090 d2).
2. `GenerateItrs(system)` creates, in one unit, one traveler per member tag that has no live traveler, on the route
   the project adopted for its class (`applies_to: {record_type: engineering.Tag, subtype: <class_code>}`), and plans
   each witness or hold inspection a step names (RT-1 behaviour). A member whose class has no adopted route is listed
   as `no ITR route for class <code>`, never an error. A second run is a no-op. At most one live traveler per tag.
   At most 500 travelers per run; the answer says how many members remain, and the next run continues.
3. An ITR is completed when the doer records the step with the check sheet as evidence: `RecordStep` with a form
   submission of the step's `form_code` and version whose subject is the traveler (RT-1 rule; the tag names no
   subject, so ADR-0051 d7 does not apply). The form may be filled on the web, on a phone or through a message thread
   as `site-forms.md` defines; completions consumes only the submitted form named on the step fact. Instruments used
   are form answers until the route `tools` key is built (Q11).
4. An ITR is verified when someone else confirms the step (`ConfirmStep`, `route.step.confirm`). The doer set of
   ADR-0040 d23 applies: whoever recorded a fact of that attempt, proposed it or sent it from a channel can never
   confirm it. ADR-0090 d6 adds the **author of every evidence submission named on the attempt** to that set, so a
   technician who filled the check sheet cannot verify it even when someone else recorded the step (the same
   `MSG_DOER` text). A rejected ITR is `RefuseStep` with a reason: the step goes back to ready and the next attempt is a new
   record. A step a tag does not need (a valve without a stroke test) is waived by a controller with a reason
   (`WaiveStep`).
5. A failed ITR raises a deficiency (or, after the punch fold, a punch item) against the traveler; the Issue engine resolves its root to the tag
   (traveler, then tag, which names nothing), so the issue is one hop from the tag and counts for its subsystem.
6. The phase of an ITR is the section's `itr_steps` value for its route and step key, joined at projection time.

Why a step and not a record of its own: the doer rule, evidence, holds, witness points, rework attempts, history, the
web record and confirm pages, the QR card, offline facts and text replies all exist for steps; an ITR record would
duplicate each of them (ADR-0051's rejected "two doors to one step").

### 3.4 Message and mobile completion (consumer only)
`site-forms.md` owns how a form is defined, published and completed on a phone or through a message. Completions
asks of it only: (1) a submission can be started from an ITR step (form code and version from the step, subject the
traveler); (2) the step fact names the submission. Verify and sign are acts: Tier B, a signed-in link, never a code
reply (ADR-0040 d18, ADR-0037 d8). Discussion of an ITR is the traveler's thread; of a walkdown, the subsystem's
thread (the thread is the log, ADR-0037 d17).

### 3.5 The turnover traveler
`CreateSystem` creates the system's turnover traveler in the same unit, as an internal act of the completions command
(ADR-0051 d10 pattern; ADR-0090 d10): route `subsystem-turnover` (slice 2 also `system-handover`) by `kind` (the subtype),
configured once (slice 2: `when: client_cosign`). Route commands sent directly cannot create or void a traveler whose subject is
a `completions.System`. `VoidSystem` voids it internally. The system's `stage` is the projector's reading of that
traveler: the last confirmed certificate step in route order, else `defined`. The certificate steps are recorded by the
completions engineer (the walkdown sheet as evidence) and confirmed by a signatory who holds the sign word.

### 3.6 Holds: certificate prerequisites as ready blockers
Completions registers one ready blocker (ADR-0051 d4) for travelers whose subject is a `completions.System`. For a
turnover step it reads the section's `holds` entry and returns the step as not ready with fixed reasons:

| Check | Blocked when | Reads |
|---|---|---|
| `itrs_phase_<P>` | any member's ITR step of phase P is not `confirmed` or `waived` | `cur_completions_itr_step` over the member links |
| `issues_<C>_closed` | an open Issue of type `deficiency` or `punch` (Q4) of category C has as subject the system or one of its members | quality `open_issues` with a join filter `belonging_to=(system id, link source module)`: subject equal to the system or to a record with an active `belongs_to` link of that source to it; one join, no id list (a request on P2-QUAL U1b, ADR-0090 d8). Before the punch fold reaches the base only `deficiency` exists as an Issue type; `punch` counts from the fold on with no completions change |
| `test_packages_passed` | always `n_a` until the register's test-package item type is built (register R13) | none |
| `subsystems_at_<S>` (slice 2) | (system level) a subsystem of the system has not reached stage S | `cur_completions_system` |
| `members_present` | the subsystem has no member | member links |

`n_a` never blocks: a check that reads `n_a` (test packages today) shows in the table and lets the step be ready.
The blocker is read once per list for all travelers on the page (RT-1 D24). `effective_states` and `ConfirmStep` both
apply it, so a hold shows on every surface that shows readiness and refuses the sign. "Resolve via" opens the ITR log
or the issue log filtered to the blocking rows.

### 3.7 Signing with an attestation (ADR-0090 d6)
The signatory opens the certificate preview (`prerequisites`), which shows the counts and the attestation hash of the
current support set: the member list, each member ITR step's state and attempt in the step's phases, and the open and
closed issues in the hold's categories, as `(record id, last_seq)` pairs, sorted, hashed. `ConfirmStep` carries that
`attest_hash`. In the unit the route first applies the ready blocker (a blocked step is refused with its reason), then calls the completions attestor, recomputes under the confirmer's viewer, and:
refuses with `prerequisites changed since you opened the certificate; open it again` when the hashes differ; refuses
with the coverage text (section 6.3) when the confirmer cannot read every member and issue of the support set; else
stores `{hash, counts}` in `Step.Confirmed.attest` (at most 2 KB; counts only, no keys). This is the shape RT-2a uses
for `ReconfigureTraveler` (`delta_hash` from the preview).

**Fail closed** (plan check F2). The completions declaration of `completions.System` in the subject registry marks
every `sign` step of its routes as attested. When the attestor for an attested step is not loaded, is not found in
the entry point group, or raises, `ConfirmStep` refuses that step with `certificate cannot be checked now` and writes
nothing; the attestor runs on a read-only connection (as RT-2a's step guards, its row Sec-G). A test removes the entry
point and makes the attestor raise, and proves both refusals and that no event is written.

**Not an oracle** (F6). The preview hash and counts, and the certificate's "Since signing" line, are computed under
the reader's viewer; a reader whose clearance does not cover the support set sees `n/a` for each, never a hash or a
`changed` that differs from what a covering reader sees.

## 4. Certificates and dossiers as generated reads

### 4.1 The certificate page
`certificate(conn, system, step, viewer)`, shown in `tl completions cert show <system> <step>`, the web certificate page
(printable), and the subsystem panel's Certificates section. Built from the turnover traveler and the attestation:

| Section | Content |
|---|---|
| Identity | `MC certificate · 200-01 Reactor feed · P200` |
| State | `Issued 2027-02-10 by <signatory>` or `Ready to sign`, `Blocked (2)`, `Superseded by attempt 2` |
| Walkdown | who recorded the walkdown and when; the walkdown sheet (the submission, read through its own class) |
| Prerequisites at signing | the stored counts: members, ITRs verified and waived per phase, issues open per category; `n/a` unless the reader covers the current support set |
| Since signing | for a covering reader: `no change` when the current hash equals the stored one, else `supporting records changed since signing` with the current counts beside the stored ones; for any other reader `n/a` (3.7, F6) |
| Client acceptance (slice 2) | the hold inspection of `client-mc` (result, recorded by, verified by), when configured |
| Attestation (technical, Ctrl+D) | the hash and the confirm event id |

A superseded certificate is the earlier confirmed attempt when a later attempt of the same step exists (`AddStep` with
a cause reference, then record and confirm again). Is a certificate also a registered document? Q12: not now; the
dossier export carries the page as a file.

### 4.2 The dossier (slice 2, unit C5; plan check F13)
`dossier(conn, system, viewer)` is the handover index of a subsystem (or a system: its subsystems in turn). Sections:
certificates (4.1 pages), ITRs (each verified step with its check sheet answers and photos, in tag and phase order),
punch (every Issue of the hold set with its closing step), witness and hold inspections, boundary documents (current
revisions through the `references` links), later test packages and register items. Each section has a count of the
rows the viewer can read and a "Missing" table of what the holds still need (unverified ITRs, open punch) for the
completeness figure.

`tl completions dossier export <system> --out <dir|zip> [--classes internal,restricted]` writes `index.csv`,
`index.html`, the certificate pages and the files, under `completions.dossier.export` (controller), CLI only: the
ADR-0019 d8 rules (classes the person names, default `internal`, never `privileged`; only what the person's viewer
reads; formula cells quoted). The export is refused with the coverage text unless the exporter's clearance covers
every record of the dossier at the named classes. The index states the class limit (`This dossier holds records up to
class internal`) and never a count of what was left out (Q13). No job and no object-store copy in slice 1; a
dossier over the size limit (Q14) is refused with the limit.

## 5. Events, feed, webhooks, reports
- Feed: a card on `System.Created` and on a confirmed certificate step (the route card names the system); ITR steps
  aggregate in bursts (`importance: low`, R-P2-16).
- Webhooks: `System.Created`, `System.Voided`, and the route's `Step.Confirmed` when the subject is a system
  (certificate issued) or a tag (ITR verified); the `attest` field travels with the event.
- Reports (§12): ITR status by system, subsystem, phase and discipline; punch by category per subsystem; certificates;
  burn-down; dossier completeness. `tl report completions` gives the first, one row per ITR step.

## 6. Confidentiality (designed in; test runs deferred, `process-v3.md` section 9)

### 6.1 The subject rule
A `completions.System` names no subject and is no confidentiality source: it is always at the lowest class (Q1). A tag
is the same. Every chain completions creates ends at one of them within two hops, so **no `SUBJECT_LINKS` row and no
source part is added**; the hidden-record statement does not grow (ADR-0041 headroom untouched: about one row spare
after option A). This holds after the owner's R18 answer (2026-12-19): a traveler takes its class from its root and is
never its own source, so the route projector reads the subject's class through the registry; completions declares a
class reader for `engineering.Tag` and `completions.System` that returns the lowest class. The register's depth lint
(P2-REGISTER U1a) is a precondition of C1a, which adds rows for both types.

| Record | Chain (existing rows) | Hops | Governs |
|---|---|---|---|
| `completions.System` | itself | 0 | lowest class |
| `route.Traveler` (ITR, subject a tag) | traveler -> tag | 1 | lowest class |
| `route.Traveler` (turnover, subject a system) | traveler -> system | 1 | lowest class |
| `forms.Submission` (check sheet or walkdown) | submission -> traveler -> tag or system; its own answer class also applies (`OWN_CLASS_TYPES`) | 2 | the submission's own class |
| `quality.Inspection` (witness or hold of a step) | inspection -> traveler -> tag or system (ADR-0051 d5: the subject names none, so the traveler) | 2 | lowest class |
| `qr.ScanCode` on a system / an ITR traveler / a step inspection | code -> system / code -> traveler -> tag / code -> inspection -> traveler | 1 / 2 / 2 | lowest class |
| `assign.Assignment` line on an ITR traveler | assignment -> traveler -> tag | 2 | lowest class (ADR-0051 d6 refuses only travelers whose subject names a subject) |
| `quality.Issue` raised on an ITR traveler, a tag or a system | issue -> root (the tag or the system) | 1 | lowest class |
| `belongs_to` member link, `references` boundary link | link, per viewer (a link whose other end is hidden is left out) | n/a | the other end |
| `techreg.Item` member (unit C7) | itself (source, ADR-0043); its own traveler -> item | 0 / 1 | the item's class |

The depth lint (register U1a) gains rows for `completions.System` and for tags as traveler subjects. A tag or system
that must one day be restricted needs a source part (bytes, after ADR-0041 option C): Q1.

### 6.2 Hidden equals missing (wording)
| Case | Answer |
|---|---|
| unknown or hidden system key, on every read and command | `system not found` (one text) |
| a member, document or issue the actor cannot read, named in a command | the missing-record text of that type; the whole command refused |
| member lists, ITR log, punch counts, dossier rows | rows the viewer cannot read are left out; counts and totals after the filter |
| subsystem progress percents and certificate counts | shown only to a viewer whose clearance covers every member and every issue counted, else `n/a` (the owner's R16 answer, 2026-12-19) |
| ITR row whose check sheet has a higher answer class | the row shows (the step is internal), its evidence answers as missing |
| certificate preview hash and counts, "Prerequisites at signing", "Since signing" | `n/a` unless the reader covers the support set; never a value that differs by reader (F6) |

### 6.3 The coverage text
Signing a certificate and (slice 2) exporting a dossier need a reader who can read everything they cover. The refusal is one
fixed text, `this needs a reader who can read the whole subsystem`; like R16's `n/a` it says that something is out of
the reader's sight, never what or how much. In slice 1 (tag members only) it can fire only on a restricted check
sheet, a restricted boundary document or a restricted punch root.

### 6.4 Security rows
| Row | What is proved | Units |
|---|---|---|
| S1 | Doer never verifies an ITR or signs a certificate: recorder, proposer, channel sender and evidence author are refused with `MSG_DOER`; a certificate step needs `route.step.confirm` and the sign word, one alone refused | C4a, C4b1 |
| S2 | No agent tool or delegation mark reaches confirm, refuse, waive, add, void, sign, generate or export; proposals stay pending until a person accepts | C1a, P-agents |
| S3 | Hidden equals missing on every completions read (five readers); counts after the filter; `n/a` and the coverage text as in 6.2 and 6.3 | C3, C4b2, t-walk |
| S4 | The attestation is recomputed under the confirmer's viewer; a stale hash is refused; `attest` holds counts only; a missing or raising attestor refuses every attested step (read-only, no event); preview and "Since signing" are `n/a` to a non-covering reader | C4a, C4b1, C4b2 |
| S5 | The dossier export: classes named, never `privileged`, formula cells quoted, CLI only, coverage required | C5 (slice 2) |
| S6 | Membership counts only `module` links; generic `AddLink` cannot add a member | C1b |
| S7 | Depth lint rows for systems and tag travelers; no chain over two hops | C1a |

Walk tests are written with each unit; running them waits for the pre-live checklist (`DEFERRED.md`), except where a
unit changes confidentiality code (none planned). Demo clause 8 (hidden) runs on SQLite in process as part of the
driver, which is cheap; the walk suites and the Postgres confidentiality run wait.

## 7. Demo clauses (`dev/demos/P2-COMPLETIONS.sh`, both adapters, full demo project P200)
People: `mokafor` admin; `lhartmann` completions engineer; `hsato` QC technician; `cbrooks` foreman; `jlee` QC lead;
`rpatel` commissioning manager; `treyes` the restricted reader; an agent token. Grants by the driver, so that every
doer refusal is the doer text and not a word refusal (F3): `hsato` and `jlee` hold `route.step.record` and
`route.step.confirm`; `lhartmann` and `rpatel` hold `route.step.record`, `route.step.confirm` and
`completions.cert.sign`; `jlee` does not hold `completions.cert.sign`. Doer refusals assert the exact text
`MSG_DOER` ("the person who did a step may not confirm it", `tl_mod_route/errors.py`).

| # | Clause | Expected result |
|---|---|---|
| 1 | publish | `co.acme.completions@1.0.0` publishes and P200 adopts it; a version whose `itr-pump` step has no phase, or whose hold names an unknown check, is refused with fixed texts |
| 2 | systems | `lhartmann` creates system `200 Reactor` and subsystem `200-01 Reactor feed`; assigns 13 tags (4 pumps, 4 motors, 4 manual valves, 1 vessel); a tag already in `200-02` is refused with `already in subsystem 200-02`; the turnover traveler exists, stage `defined` |
| 3 | generate | `GenerateItrs 200-01`: 12 travelers; ITR log shows 36 rows (A 16, B 16, C 4); the vessel is listed `no ITR route for class Vessel`; a second run creates nothing |
| 4 | ITR | `hsato` records `200-P-1001/a-install` and `200-P-1001/a-align` with check sheets `itr-pump-a01`, `itr-pump-a02`; `hsato` tries to confirm `a-install`: `MSG_DOER`; `hsato` submits sheet `itr-motor-a01` for a motor and `cbrooks` records the step naming it; `hsato` tries to confirm it: `MSG_DOER` (evidence author); `jlee` refuses `a-align` with a reason (back to ready) and confirms `a-install`; the ITR log reads Verified 1, Completed 1 |
| 5 | holds | `lhartmann` raises a category-A deficiency against `200-01`; `mc` prerequisites: `itrs_phase_A blocked (1 of 16 verified)`, `issues_A_closed blocked (1)`, `test_packages_passed n_a` (not blocking) |
| 6 | sign | the remaining A ITRs verified and the deficiency closed; `lhartmann` records the `mc` walkdown and tries to sign: `MSG_DOER`; `jlee` tries: the word refusal; `rpatel` opens the preview (hash h1); meanwhile a category-A deficiency is raised and closed; `rpatel` signs with h1: `prerequisites changed since you opened the certificate; open it again`; the preview shows h2; `rpatel` signs; stage `mc` |
| 7 | certificate | `tl completions cert show 200-01 mc` as `rpatel`: signatory, date, counts, `no change`; a B ITR verified: still `no change`; a member removed: `supporting records changed since signing` with both counts |
| 8 | hidden (SQLite, in process) | one check sheet of a restricted answer class and one restricted boundary drawing: as `treyes` the ITR row shows with its evidence missing, the drawing link is left out, counts after the filter, the percent, the preview hash and "Since signing" read `n/a`; as `rpatel` all visible |
| 9 | agents | the agent proposes subsystem `200-02` and its members: pending until `lhartmann` accepts; the agent reads the ITR log through MCP at the lowest class; no agent tool can verify, sign, generate or export |
| 10 | report | `tl report completions --format csv` gives the same rows and order as `tl completions itr ls --all` |

Slice 2 clauses: 11 dossier (index, Missing table, controller export with the class limit, user refused, no HTTP or MCP
export, export refused with the coverage text for `treyes`); 12 RFC and RFSU with client acceptance; 13 supersede by
`AddStep`; 14 handover of system `200` after its subsystems reach RFSU; 15 burn-down.

## 8. Build units, sizes, merge order
The unit table, sizes, waves, merge order, pins lines and owner-gate classes are in `docs/tickets/P2-COMPLETIONS/README.md`
(single source). In short: slice 1 is 8 small pieces (C1a record and commands, C1b link source and membership, C2
section and generation, C3 views, C4a route attestor, C4b1 holds and attestor, C4b2 certificate, P-agents) and 14
cheap-tier tickets, about 13 points nominal and 17 to 19 at RT-1's 1.4 overrun. Slice 2 holds C5 dossier, the cut scope
of F11 (edit, void, RFC, RFSU, handover, client acceptance, burn-down), C6 reconfigure and C7 register members.

## 9. Risks
| Risk | Mitigation |
|---|---|
| Completions builds on unbuilt pieces of P2-QUAL (U0 registry and subtype, U2a sign and blockers, U1b `open_issues`) | C1a to C3 need only U0; C4a only U2a; C4b1 U1b (with the `belonging_to` filter). The punch fold stage is off the path: holds count category-A deficiencies, and punch items join when the fold lands |
| A route contract change (attestation, evidence author in the doer set) on route files that RT-2a and the register also edit | C4a is in the RT-2a route file-order table (`docs/tickets/P2-RT2A/README.md`); its new code is in a new file `attest.py`; RT-1 fixtures pinned unchanged; fails closed |
| One traveler per tag spanning A, B and C: a class change or a new route version mid-project | reconfigure (C6); until then a controller waives and adds steps; the traveler keeps history |
| Scale: 10^4 tags, 3 to 6 ITRs each; lists, the blocker and the attestation must stay fast | `cur_completions_itr_step` one row per step, indexed by subsystem and phase; blocker batched per page; attestation over the support set in one statement; speed budget at release |
| Aggregates over hidden records (punch roots, check sheets, later items) | filter before aggregate; `n/a` rule; coverage text; walks written (runs deferred) |
| Free-text `system` on issues does not match subsystem keys | holds count by issue subject (the system or a member), not by the text; the walkdown raises against the subsystem record |
| Client co-signature without party accounts | a hold inspection recorded by an internal account for the client (ADR-0040 d27); guest-link signing later with external parties |
| Manifest generator not on the base | T-surf splits into hand tickets; the plan does not assume the generator |

Not now (beyond slice 2): preservation routines; vendor ITRs by party; client certificate forms per contract; the dossier index as a
PDF and a dossier job in the object store; RFSU procedures; register items as members (C7); test packages; automatic
ITR generation on membership; `tools` key checks on ITR instruments; a completions lake mart; the legacy completions
loader; system import from CSV (Q15).

## 10. Owner questions (each with a recommended default; the build proceeds on the default)
| # | Question | Gate | Default |
|---|---|---|---|
| Q1 | Systems, subsystems and tags are always at the lowest class (no source part, no subject row). A restricted system later costs a source part after ADR-0041 option C. Acceptable? | confidentiality | yes |
| Q2 | ITR verification uses `route.step.confirm` (controller, never the doer), with no completions sign word. A QC-only verify word would need the sign rule to accept a word of the module that declared the subject type (ADR-0090 d2 note) | access | yes, no ITR sign word now |
| Q3 | System and subsystem keys are the client's numbers (rule `external`, pattern-checked), never allocated | numbering | yes |
| Q4 | An open category-A deficiency holds MC like punch A (quality OQ6) | none | yes |
| Q5 | Keep the generated `cur_completions_itr_step` table (fast lists) rather than joining route tables on read | schema | yes |
| Q6 | ITRs are generated by an explicit `GenerateItrs`, not automatically on membership | none | yes |
| Q7 | Removing a member from a certified subsystem is allowed and shows on the certificate as "changed since signing", rather than refused | none | yes |
| Q8 | Agents may propose systems and members, read at the lowest class, and (from RT-2a) propose ITR step facts; never verify, sign, void, export, or generate | access | yes |
| Q9 | Completions reads open to agent tokens at the lowest class from slice 1 (unlike the register's closed slice 1) | access | yes: the data is all at the lowest class |
| Q10 | `TagClass.itr_templates` stays in the schema unused; routes by class replace it | schema | yes; removal is a later schema clean-up |
| Q11 | Instruments used on an ITR are check sheet answers until the route `tools` key is built | none | yes |
| Q12 | A certificate is a generated page, not a registered document | none | yes |
| Q13 | The dossier index states its class limit but never a count of what was left out | confidentiality | yes |
| Q14 | Dossier export size limit for slice 1 (CLI, synchronous) | none | 2 GB of files per export; larger later by job |
| Q15 | Systems are created by command and seed in slice 1; a CSV import of the system breakdown comes later | none | yes |
| Q16 | Two sign words: `completions.cert.sign` (MC, and in slice 2 RFC, RFSU) and `completions.handover.sign` (slice 2); finer words per certificate wait for row 9 | access | yes |
| Q17 | Slice 1 leaves out the dossier, edit and void, RFC, RFSU, handover, client acceptance and burn-down (plan check F11, F13); they are slice 2 before the Phase 4 exit | none | yes |
| Q18 | The author of a check sheet counts as a doer of the step it evidences (ADR-0090 d6), for every traveler, not only ITRs | access | yes: tighter, and RT-1 fixtures do not change |
