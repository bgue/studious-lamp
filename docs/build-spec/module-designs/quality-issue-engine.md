# Quality: one Issue engine, inspections and ITPs as views of a Route, calibration

This is the design of roadmap row 5 (`docs/build-spec/roadmap-2026-12-10.md`): one Issue engine for NCR, CAR, QSR,
punch items, deficiencies and calibration findings, then inspections, ITPs, deficiencies on completion and
calibration. It replaces Phase 3 I1 and I2 as written in `09-phase3-plan.md` and the record list of
`module-designs/quality.md`. Status: design v0.1, 2026-12-19, for the owner. Decisions that change a contract are in
`docs/adr/0050-quality-issue-engine.md` and `docs/adr/0051-route-amendments-for-quality.md` (both proposed). The build
plan is `docs/tickets/P2-QUAL/README.md`. Brief §9 M5, §10.5, §12. Rules that bind it: ADR-0040 (Route, Step,
Traveler), ADR-0016 (hidden equals missing), ADR-0034 (no legacy before first deployment), `process-v3.md`.

## 1. The five decisions

1. **An Issue is a record; its life is a Traveler on it.** `quality.Issue` holds the register fields (type,
   severity, owner, due date, subject, impacts). Its states are the steps of a Route chosen by issue type
   (`issue-ncr`, `issue-punch` ...) and run by the route engine built in RT-1: facts recorded, acts confirmed by
   someone other than the doer, evidence by form code, holds as linked inspections. No hand-written state list.
2. **One record type, six issue types.** NCR, CAR, QSR, punch item, deficiency and calibration finding are one table
   with an `issue_type` column, one set of words and one projection. Type decides the key prefix, the Route and the
   fields that apply.
3. **The issue stores its root subject.** Whatever an issue is raised against, the handler stores the record that
   governs visibility (the root of that record's chain) as `subject_id`, and the record it was raised against as
   `about_id`. A CAR copies its NCR's root. So every issue is one hop from its root, and its traveler, gate
   inspections and evidence forms stay within the two hops the confidentiality engine follows. One new
   `SUBJECT_LINKS` row is added and the punch row is removed: net zero rows once the punch fold lands.
4. **The punch item becomes issue type `punch` in place.** Its keys (`P123-PUN-0001`), CLI verbs, API paths, MCP
   tool, terminal log and `d` key stay; the record type, events, table and words change once (ADR-0034, nothing is
   deployed). What is touched is listed in section 3.8.
5. **ITPs are a generated read of a route version; inspections stay the existing record.** An ITP is the list of a
   route's inspection steps (point, checklist, party, who may sign). ITP compliance is planned against done per
   traveler or work package, read from the traveler steps and the linked inspections. No ITP record, no template.

## 2. What exists and what it becomes

| Part (in the tree at `75343c8ac`) | Today | After this design |
|---|---|---|
| `quality.PunchItem`, 6 commands, 6 events, `cur_quality_punch_item`, words `quality.punch.*` | Built (P2-PUNCH) | Issue type `punch`; record type, events, table and words replaced; surfaces kept by name |
| `quality.Inspection`, `quality.Checklist`, 11 commands | Built (P2-INSP) | Kept. `Inspection.ResultRecorded` gains `instrument_ids`; `Inspection.Planned` gains its missing `record_id`; a failed question raises a deficiency (owner question OQ2) |
| Route gate step plans an inspection | Built (RT-1 `tl_mod_route/handlers/create.py`): every included step with an `inspection` key runs a nested `PlanInspection` (subject = the traveler, `for_iwp_id`, `point`) in the traveler's unit, refused unless the actor also holds `quality.inspection.plan` (ADR-0040 d11) | Kept; the subject rule gains a depth rule (ADR-0051 d5) |
| `Inspection.Planned` payload | Defect: the handler (`handlers/inspection.py` `_plan`) writes no `record_id` though `events.yaml` requires it; the card names no record (DEFERRED, S9) | Fixed in unit U1 (a handler fix, no schema change); then the webhook scenario uses the real commands |
| Route engine: `CreateTraveler`, `RecordStep`, `ConfirmStep`, `RefuseStep`, `HoldStep`, `LiftHold`; `effective_states`; doer set | Built (RT-1); subject must be an `awp.ScopeItem` | Subject types become a registry; `WaiveStep`, `AddStep`, `VoidTraveler` are built (ADR-0040 d12 already names the first two) |
| Route keys `sign`, `tools`, `on_reject` | In `UNBUILT_KEYS`; publish refuses them | `sign` turned on for module words (ADR-0051 d3); `tools` and `on_reject` stay off |
| Instruments, calibration, NCR, CAR, QSR, deficiency | Not built | New (sections 3 and 4) |
| Midnight flake `test_punch_commands.py::test_valid_time_is_not_in_the_future_nor_before_the_raise_day` | Fails 00:00 to 01:00 UTC (DEFERRED) | Fixed with a fixed clock in U1; the test is rewritten in U3 anyway |

## 3. The Issue engine

### 3.1 The record

`quality.Issue`, key per type, offline class `draft_only` (`RaiseIssue` is the draft: a walkdown raises punch items and
deficiencies offline, numbering on the authority).

| Field | Meaning |
|---|---|
| `issue_type` | `ncr`, `car`, `qsr`, `punch`, `deficiency`, `calibration` (closed enum) |
| `subject_id` | The root record that governs visibility (3.6). Null: the issue is its own subject at the lowest class |
| `about_id` | The record it was raised against (a traveler, inspection, scope item, instrument, document, tag ...); also a `raised_against` link |
| `from_issue_id`, `link_kind` | The issue it came from: `addresses` (CAR to NCR), `escalated_from` (deficiency or punch to NCR), `finding_of` (QSR finding) |
| `severity` | `minor`, `major`, `critical` (NCR, CAR, QSR, calibration); null for punch and deficiency |
| `category` | `A`, `B`, `C` (punch, deficiency); default B |
| `area`, `system` | Text at most 64 (kept from punch; completions reads `system`) |
| `owner_kind`, `owner_ref` | Who must act: `person` (account id) or `party` (`correspondence.Party` id); never free text |
| `due_on` | Date; overdue is computed on read with a passed-in `today`, never stored, never a clock job |
| `cost_impact`, `cost_code`, `schedule_impact_days`, `activity_ref` | Impact hooks (3.7) |
| `traveler_id` | The traveler that carries its steps (set in the raise unit) |
| `status`, `stage`, `closed_on` | Projection only: `Open`, `Closed`, `Void`; `stage` = the key of the first step in file order that is not confirmed or waived |

Key prefixes (numbering patterns, a human gate): `NCR`, `CAR`, `QSR`, `PUN` (unchanged), `DEF`, `CAL`; instruments `INST`.

### 3.2 States come from a Route

Each issue type names one route in a company package `co.acme.quality-routes@1.0.0`, adopted per project by the
existing pins (company default, project override; ADR-0040 d4). `applies_to: {record_type: quality.Issue, subtype:
ncr}` matches on `issue_type` (`subtype` is listed in ADR-0040 d4, not yet in the format; ADR-0051 d2). A `when`
reads the issue's own fields, so a major NCR gets a client concurrence step and a minor one does not, decided once at
raise and recorded on the traveler (ADR-0040 d7). Example, the NCR route:

```yaml
- id: issue-ncr
  version: 1
  title: Nonconformance
  applies_to: {record_type: quality.Issue, subtype: ncr}
  dial: controlled
  steps:
    - key: disposition
      name: Disposition
      instruction: Propose use as is, repair, rework or reject, with the technical reason.
      evidence: {form: ncr-disposition, version: 1}
      sign: quality.ncr.disposition
    - key: client-concurrence
      name: Client concurrence
      instruction: Obtain the client's concurrence with the disposition.
      when: {q: severity, in: [major, critical]}
      after: [disposition]
      inspection: {point: review, checklist: ncr-concurrence, party: client}
    - key: correct
      name: Correction
      instruction: Carry out the disposition and record what was done.
      after: [disposition]
      evidence: {form: ncr-correction, version: 1, min_photos: 1}
    - key: verify
      name: Verification
      instruction: Re-inspect the corrected work.
      gate: true
      inspection: {point: hold, checklist: ncr-verify, party: contractor}
    - key: close
      name: Close
      instruction: Close when every corrective action addressing this NCR is closed.
      after: [verify]
      sign: quality.issue.close
```

The six shipped routes (all `controlled`, the only dial RT-1 publishes):

| Type | Steps | Who records (fact) | Who confirms (act, never the doer) |
|---|---|---|---|
| `ncr` | disposition, client-concurrence (`when` major or critical), correct, verify (hold), close | engineer; contractor | QA (`quality.ncr.disposition`); QC; QA (`quality.issue.close`) |
| `car` | root-cause (form `car-root-cause`, method 5-why or fishbone), actions (form `car-actions`), actions-done, effectiveness (after a date the form names), close | the CAR owner | QA; effectiveness by a person other than the owner |
| `qsr` | issue (form `qsr-report`), response (the party, recorded by an internal account until party readers exist, ADR-0040 d27), accept, close | surveillance lead; party | QA |
| `punch` | fix, close | the assignee (today "clear") | a controller (today "verify") |
| `deficiency` | fix, verify | the responsible person | QC |
| `calibration` | impact (the impact list, 4.3), disposition of affected inspections, close | calibration coordinator | QA |

A route without `credit` earns nothing (RT-1 D2); issue travelers feed no progress. A step the type does not need for
one issue (a correction under "use as is") is waived (`WaiveStep`, `route.step.waive`, controller, reason required).

### 3.3 Severity, ownership and due dates

Severity and category are fields set at raise and changed by `EditIssue`; a change after raise does not reconfigure
the traveler (ADR-0040 d7); a controller reconfigures later when `ReconfigureTraveler` is built (not here). The owner is
a person or party reference. Due dates are plain dates; the correspondence response clock (P3-Q2) is not reused in
this increment (section 9). Escalation is a filter (`overdue`) and a raise of an NCR from a deficiency or punch item,
not a background job.

### 3.4 Root cause and corrective action links

- `RaiseIssue(issue_type=car, from_issue_id=<NCR>)` writes the link `addresses` (CAR to NCR) and copies the NCR's
  `subject_id`. An NCR may have several CARs; a CAR addresses one NCR or none (a CAR from an audit).
- A deficiency or punch item escalates by `RaiseIssue(issue_type=ncr, from_issue_id=<it>)` with `escalated_from`.
- **Closure rule:** the `close` step of an issue is not ready while an issue linked to it by `addresses` or
  `escalated_from` is not Closed or Void. It is a ready blocker that quality registers with the route engine
  (ADR-0051 d4), read on demand, so it holds on every surface that shows readiness and on `ConfirmStep`.
- Affected records: `LinkAffected(issue, record_ids[])` adds `affects` links in one unit (at most 200), each record
  checked visible to the actor; a hidden one refuses the whole command with the missing-record text.

### 3.5 Closure evidence and the doer rule

Evidence is the step's `evidence` key: a form template by its form code and version (RT-1 matches `t.form_code`), a
minimum photo count, files. The evidence form is filled with the issue as its subject (3.6). The doer set and the
"seen facts" refusals are RT-1's (ADR-0040 d23): a person who recorded any fact of a step attempt, proposed it or
sent it from a channel can never confirm it. A step with `sign` needs `route.step.confirm` **and** the named word
(ADR-0051 d3), so the disposition of an NCR needs `quality.ncr.disposition` and its close `quality.issue.close`.
Disposition shown in the register is the `disposition` answer of the form on the last confirmed `disposition` step,
read through the form submission's own class filter (`OWN_CLASS_TYPES`, L-P2-MOD3-4: a copied text is re-checked for
each reader).

### 3.6 Confidentiality: the root subject rule

The engine follows at most two hops (`_HOPS = 2`); the record reached on the last hop governs, and a traveler or an
issue has no class of its own. A chain of three would let a traveler govern and leak a restricted root. So:

| Record | Names | Hops to the root | Row |
|---|---|---|---|
| `quality.Issue` | `subject_id` = root of `about_id` (the handler walks up at most two hops; the actor must read `about_id`) | 1 | **new** `("quality.Issue", "cur_quality_issue", "id", "subject_id")` |
| CAR, escalated NCR | the root copied from the issue it comes from | 1 | same row |
| `route.Traveler` on an issue | the issue | 2 | existing |
| `quality.Inspection` planned by an issue's gate step | the issue, not the traveler (ADR-0051 d5) | 2 | existing |
| `forms.Submission` as issue evidence | the issue (`RecordStep` refuses evidence whose subject is not the traveler's subject or the traveler) | 2 | existing |
| `qr.ScanCode` of an issue | the issue | 2 | existing |
| `quality.Instrument` | nothing: its own subject, lowest class | 0 | none |
| `assign.Assignment` line on an issue traveler | traveler, issue, root: 3 | refused (ADR-0051 d6) | none |
| `quality.PunchItem` | removed with the punch fold | | **removed** |

Net `SUBJECT_LINKS` rows: +1 at U1, -1 at U3, so 0 at DONE. **The build depends on ADR-0041 HSQL-S1 (option A) being
merged first:** the statement has about 347 bytes of headroom (unverified, ADR-0041 context), a row costs about 900, and
U1 adds its row before U3 removes the punch row; two new module record types also lengthen the type lists. If HSQL-S1
slips, U1 and U3 merge as one unit, and the cap test must still show the spare before merge.

### 3.7 Cost and schedule impact hooks

`SetIssueImpact` (controller word `quality.issue.impact`, delegation `excluded:money`) sets `cost_impact` (an estimate
in project currency, not a value line), `cost_code`, `schedule_impact_days`, `activity_ref`. Two read hooks, no writes
into other modules: `issue_impacts(conn, scope, viewer)` for the cost module (rework by cost code) and an "open issue on
a linked activity" candidate constraint shown to the planner, raised by a person (ADR-0040 d19). No money moves.

### 3.8 The punch item becomes an issue type (migration-free)

Nothing is deployed (ADR-0034), so the fold rewrites once: no upcaster, no dual read, fixtures regenerated.

| Kept (same name, re-pointed) | Changed | Removed |
|---|---|---|
| Keys `P123-PUN-nnnn`; `tl punch raise|clear|verify|reopen|void|ls|show|export`; `/punch` read routes and their body shapes; MCP `list_punch_items`, `get_punch_item`; TUI `punch_text.py`, `widgets/punch_log.py`, the `d` key; CREATE_UI row and web create form; models `CreateFromFragment` target; `tl report quality` punch rows; seed and `dev/demos/P2-PUNCH.sh` texts | Commands `RaisePunchItem` and the rest become thin type-fixed commands over the engine (`RaisePunchItem` = `RaiseIssue` with `issue_type=punch`; clear = `RecordStep(fix)`; verify = `ConfirmStep(close)`; reopen before verify = `RefuseStep`, after = `AddStep`; void = `VoidIssue`); `propose_punch_item` becomes `propose_issue` with a type; events `PunchItem.*` become `Issue.*` plus route step events; table `cur_quality_punch_item` becomes a view filter on `cur_quality_issue`; words (section 8); inspection reject raises `deficiency` (OQ2) | Schema `punch_item.yaml`, the six `PunchItem*Payload` classes, `quality-punch-item` workflow file, the `quality.PunchItem` `SUBJECT_LINKS` row, the six `quality.punch.*` words |

About 180 files mention punch (33 in the module, 20 TUI tests, 14 API tests, 12 models, 10 MCP tests). Most only read
the punch view or call the punch commands, which keep their names. The tests that assert `PunchItem.*` event types,
the punch workflow or `cur_quality_punch_item` are rewritten in U3; none is skipped.

## 4. Inspections, ITPs, deficiencies, calibration

### 4.1 The gate step that plans an inspection

RT-1 plans one `quality.Inspection` per included step with an `inspection` key when the traveler is created, in one
unit, and refuses the traveler when the actor lacks `quality.inspection.plan`. The step's state follows the
inspection: a hold step is ready to pass only when its inspection is accepted and verified. This design keeps that and
adds two rules: the inspection's subject is the traveler's subject when the traveler's subject itself names a subject
(issue travelers; ADR-0051 d5), and `Inspection.Planned` carries `record_id` (U1).

### 4.2 ITPs as generated views

- **ITP of a route version** (`itp_of(route)`, pure): one row per included-by-default step with an `inspection` key:
  step, point (H, W, R, S), checklist id and version, attending party role, who may sign (the `sign` word, else
  `quality.inspection.verify`), the steps it gates, and the `when` that includes it. Read `tl itp show
  <package>/<route>@<version>`, `GET /quality/itp/{package}/{route}/{version}`, CSV export. A route is company
  configuration at the lowest class and carries no project text, so this read has no subject.
- **ITP compliance** of a traveler, an IWP or a project: per inspection step, planned, scheduled, done, result,
  verified and open deficiencies, joined from `cur_route_traveler_step` and `cur_quality_inspection` through the
  viewer's filter; counts after the filter. It replaces `cur_quality_itp_compliance` of the Phase 3 plan (no
  projection). The readiness check `inspections_planned` is unchanged.
- Witness points do not block readiness; hold points do (ADR-0040 d11). Who may attend: the party role is stored;
  an internal account records the result for the client until party readers exist (ADR-0040 d27).

### 4.3 Calibration

`quality.Instrument` (key `INST`, offline `none`): serial, kind, range, owner party, `interval_days`, `due_on`,
`status` stored as Active, Failed or Retired; Due and Overdue are computed on read with a passed-in `today`.

| Event | Kind | Word |
|---|---|---|
| `Instrument.Registered`, `Instrument.Edited` | act | `quality.instrument.edit` (user) |
| `Instrument.Calibrated` (`calibrated_on` valid time, `due_on`, certificate file id, lab) | fact | `quality.instrument.edit` |
| `Instrument.CalibrationFailed` (`failed_on`, reason, `issue_id`) | act; raises a `calibration` issue about the instrument in the same unit | `quality.instrument.fail` (controller) |
| `Instrument.Retired` | act | `quality.instrument.fail` |

`RecordInspectionResult` gains `instrument_ids` (at most 5); a past-due or failed instrument is refused when
`quality.calibration.block_mode` is `hard` (default, OQ5) or recorded with a warning when `soft`. The **impact read**
lists the inspections that used the instrument with `done_at` after its last good calibration, through the viewer's
filter; `LinkAffected` links them to the calibration issue in one step. The instrument use is a generated child table
`cur_quality_inspection_instrument` (rebuildable).

### 4.4 Deficiencies and completions (row 8)

A deficiency is found during the work (an inspection's failed question, a walk); a punch item is found at a
completion walkdown. Both carry `category`, `area` and `system`. Completions (row 8) reads them, never writes them:
its `punch_a_closed` prerequisite counts open category-A issues of type `punch` and `deficiency` (OQ6) whose `system`
or about-record falls in the subsystem, through `open_issues(conn, scope, viewer, types, category, system)`. ITR
generation from routes (row 8) uses the same traveler mechanism as issues; no completions schema is designed here.

## 5. Data model

### 5.1 Streams and events (module `quality`, schema gate)

| Stream | Event | Kind | Notes |
|---|---|---|---|
| `quality.Issue` | `Issue.Raised` | fact | `record_id`, type, subject, about, from, link kind, severity, category, area, system, owner, due, `traveler_id`, `raised_by`; feed card on raise |
| | `Issue.Edited` | act | changed fields only; `expected_version` |
| | `Issue.ImpactSet` | act | the four impact fields; `feed_policy: none` |
| | `Issue.Voided` | act | reason; voids the traveler in the same unit |
| `route.Traveler` (subject the issue) | `Traveler.Created`, `Step.*` | as ADR-0040 d12 | built; `Step.Waived`, `Step.Added`, `Traveler.Voided` turned on here |
| `quality.Instrument` | four events of 4.3 | | |
| `quality.Inspection` | `Inspection.ResultRecorded` | fact | gains `instrument_ids` (additive field) |

Projections (generated DDL): `cur_quality_issue` (with `status`, `stage`, `closed_on` maintained by the quality
projector from `Issue.*` and from the step and traveler events of travelers whose subject is an issue, matched by
`traveler_id`; rebuildable in ledger order), `cur_quality_instrument`, `cur_quality_inspection_instrument`.

### 5.2 Commands

| Command | Word (table word) | Delegation | Proposable | Offline |
|---|---|---|---|---|
| `RaiseIssue` (nested `CreateTraveler`; actor needs `route.traveler.create` and, with a gate step, `quality.inspection.plan`) | `quality.issue.raise` (user) | `eligible` | `propose_issue` | draft |
| `EditIssue` | `quality.issue.edit` (user) | `excluded:reserved` | no | central |
| `SetIssueImpact` | `quality.issue.impact` (controller) | `excluded:money` | no | central |
| `LinkAffected` | `quality.issue.edit` (user) | `excluded:reserved` | no | central |
| `VoidIssue` (nested `VoidTraveler`) | `quality.issue.void` (controller) + `route.traveler.void` | `excluded:reserved` | no | central |
| `RecordStep`, `HoldStep` on an issue traveler | `route.step.record`, `route.step.hold` (user) | as RT-1 | `RecordStep` later (RT-2a) | facts only |
| `ConfirmStep`, `RefuseStep`, `WaiveStep`, `AddStep`, `LiftHold` | `route.step.confirm` / `route.step.waive` (controller) + the step's `sign` word | `excluded:reserved` | never | central |
| `VoidTraveler` | `route.traveler.void` (controller) | `excluded:reserved` | never | central |
| `RegisterInstrument`, `EditInstrument`, `RecordCalibration` | `quality.instrument.edit` (user) | `excluded:reserved` | no | central |
| `FailCalibration`, `RetireInstrument` | `quality.instrument.fail` (controller) | `excluded:reserved` | never | central |
| `RaisePunchItem` ... `VoidPunchItem` (kept names, 3.8) | the issue and route words above | as the command they wrap | `propose_issue` | as today |

### 5.3 Read paths (all `quality.view` plus the class filter; agents closed until listed)

`issues(conn, scope, viewer, filters, page)`, `issue(conn, key, viewer)` (with its steps from the traveler views,
links, affected records), `issue_export`, `open_issues` (completions), `issue_impacts` (cost),
`itp_of(route)`, `itp_compliance(conn, scope, viewer, traveler|iwp)`, `instruments`, `instrument`, `calibration_due(
today)`, `calibration_impact(instrument)`. A list or record read is at most 5 statements (RT-1 D24); hidden and
unknown keys answer the same text; totals are taken after the filter.

## 6. Demo clauses (`dev/demos/P2-QUAL.sh`, both adapters, full demo project)

| # | Clause | Expected result |
|---|---|---|
| 1 | Punch walkdown as before: `tl punch raise` in area A1; the assignee clears it; the clearer tries to verify; a controller verifies | Key `P123-PUN-nnnn`; the clearer is refused with the doer text; the item reads Closed; `tl punch ls` shows the same columns as the P2-PUNCH demo |
| 2 | A hold inspection's required question fails | Result `reject`; one deficiency `DEF` category A appears, linked to the inspection; the `Inspection.Planned` event of the gate carries `record_id` and its feed card hides with the traveler |
| 3 | Raise a major NCR and a minor NCR against a concrete traveler | Both get `issue-ncr@1` travelers; the major one has the step `client-concurrence`, the minor one shows it excluded with the reason `when: severity in [major, critical]` |
| 4 | The engineer records disposition `repair` with form `ncr-disposition`; the engineer, then a controller without `quality.ncr.disposition`, then QA with it try to confirm | Refused (doer), refused (word), confirmed; the register column Disposition reads `repair` |
| 5 | NCR to CAR to closure: raise a CAR addressing the NCR; correct and verify the NCR; try to close it; finish the CAR (root cause, actions, effectiveness by another person); close the NCR | Close refused with "open corrective action P123-CAR-0001"; after the CAR closes the NCR close step is ready; QA closes; both Closed; NCR Links show `addresses` |
| 6 | Calibration: register gauge `INST-0001`, record a calibration; record an inspection with it; fail the calibration; open the impact read; link all | A `CAL` issue appears about the instrument; the impact read lists that inspection; after link it shows under Affected; a new result with the failed gauge is refused (`hard`) |
| 7 | ITP of `co.acme.routes/concrete-pour@1` and of `issue-ncr@1`; ITP compliance of the demo IWP | Rows Step, Point, Checklist, Party, Signs; compliance counts planned 1, done 1, verified 1 after the RT-1 driver run |
| 8 | Hidden equals missing: an NCR and its CAR on a restricted scope item, read by a plain user over CLI, API, MCP, QR card, feed, export and `tl report quality` | Each answer equals the answer for a key that never existed; register totals and ITP counts unchanged |
| 9 | An agent proposes an NCR and a deficiency | Both pending until a person accepts; no agent tool records a disposition, confirms, closes, waives or fails a calibration |
| 10 | Report: `tl report quality --format csv` | One row per issue (type, key, stage, status, severity, category, due, owner, impacts); same rows and order as `tl issue ls --all` |

## 7. Pins and surfaces

### 7.1 Pin list (RT-1 lessons: S8 and S9 existed only for this class; L-P2-MOD3-1, L-P2-VP2-1, L-P2-MOD2-1)

Each unit's gate names the pins its diff moves, `ls`-checked, and its report says which moved:
`schema/settings/access-words.yaml` and `test_access_words` (+10 words, -6 punch words); `tests/tools/proposable_exclusions.toml`
and `delegation_marks.toml` (new commands, `propose_punch_item` renamed); `test_api_proposals` term sum; module-roles
snapshot; `test_modules_offline` (Issue draft, PunchItem gone); `tl_core/confidentiality.py` `SUBJECT_LINKS` and
`test_hidden_sql_equal_old.py` `TABLES`; `test_hidden_sql_size` (spare printed); numbering patterns (`NCR CAR QSR DEF
CAL INST`); `cards.py` `POLICY_EVENT_TYPES` for every `feed_policy: none` event; webhook `scenario.py` rows (new
`Issue.*`, `Instrument.*`, route waive/add/void; `PunchItem.*` removed); `AGENT_MAY_NOT` rows for the new reads;
`test_module_hooks_api` route set; `docs/reference/openapi.json` (regenerated, the baseline never refreshed by a unit);
`tl_web` mirror count, `PAGE_MODULES` (both lists), `walk.py` `NO_RECORD_TEXT`; `OLD_GROUPS` (+`issue`, `instrument`,
`itp`); twin walk `_FULL` counts; the route package fixture checks (`sign`, `subtype` moving from unbuilt to built).

### 7.2 What a manifest generator could produce (module-accel idea 1; not a dependency)

Could be generated from a reviewed `surfaces.yaml`: the API read shims (`/quality/issues`, `/issues/{key}`,
`/issues/export`, `/instruments*`, `/itp/*`), CLI read verbs (`tl issue ls|show|export`, `tl instrument ls|show|due`,
`tl itp show`), `WebReadClient._call_view` methods and the mirror count, `NO_RECORD_TEXT` stubs, `PAGE_MODULES`
lines, `proposable_exclusions.toml` and delegation rows, webhook scenario rows, `command_words`, report row
registration. Never generated: `SUBJECT_LINKS`, the root subject walk, the ready blocker, the walk world and its
hidden record, the `sign` words, any SQL or viewer code (module-accel section 5). If the generator is not merged when
U6 starts, U6 is hand-written tickets as in RT-1.

## 8. Owner questions and access words

| # | Question | Recommended default |
|---|---|---|
| OQ1 | Each issue carries a traveler (a second record, key `TRV`) so its states come from a route. Hide issue travelers from the traveler log by default? | Yes: one engine; the traveler log filters to scope-item travelers unless asked |
| OQ2 | A failed inspection question raises a **deficiency** (new) instead of a punch item (today)? | Yes: punch is the completion walkdown; P2-INSP demo clause 2 text changes |
| OQ3 | Retire the six `quality.punch.*` words into one `quality.issue.*` family plus two sign words? | Yes (table below) |
| OQ4 | An issue has no class of its own; it is as visible as its root subject. A commercially sensitive NCR on an open record would be visible to every `quality.view` reader | Yes for now; an own class costs a source row and bytes (after ADR-0041 option C) |
| OQ5 | Past-due or failed instrument: refuse (`hard`) or warn (`soft`)? (P3-Q6) | `hard` |
| OQ6 | Does an open category-A deficiency block mechanical completion like punch A? | Yes |
| OQ7 | Cost impact: an estimate visible to every quality reader, set by a controller | Yes; no value lines, no money export |
| OQ8 | Agents may propose issues and (from RT-2a) step facts; no auto-accept in this increment | Yes |
| OQ9 | Assigning issue steps through `assign` (field loop F2: punch by QR with a text) needs a third hop. Wait for ADR-0041 option C? | Yes; the issue's owner field names who acts meanwhile |
| OQ10 | Should the verifier of a CAR's effectiveness differ from the NCR's closer? | No extra rule; doer-never-confirms per step is enough |

**Access words** (the owner reviews access system-wide afterwards; ADR-0050 and ADR-0051 consequences):

| Word | Table word | Commands | New, kept or retired |
|---|---|---|---|
| `quality.issue.raise` | user | `RaiseIssue`, `RaisePunchItem` | new |
| `quality.issue.edit` | user | `EditIssue`, `LinkAffected`, `EditPunchItem` | new |
| `quality.issue.impact` | controller | `SetIssueImpact` | new |
| `quality.issue.void` | controller | `VoidIssue`, `VoidPunchItem` | new |
| `quality.issue.close` | controller | sign word on `close` steps | new |
| `quality.ncr.disposition` | controller | sign word on the NCR `disposition` step | new |
| `quality.instrument.edit` | user | `RegisterInstrument`, `EditInstrument`, `RecordCalibration` | new |
| `quality.instrument.fail` | controller | `FailCalibration`, `RetireInstrument` | new |
| `route.traveler.void` | controller | `VoidTraveler` (also needed by `VoidIssue`) | new (route) |
| `route.step.waive` | controller | `WaiveStep` | kept (in the table since RT-1; command new) |
| `route.step.record`, `route.step.hold`, `route.step.confirm`, `route.traveler.create` | user, user, controller, user | issue step facts and acts, `AddStep` (confirm) | kept |
| `quality.view`, `quality.inspection.*`, `quality.checklist.*` | as today | as today | kept |
| `quality.punch.raise`, `.edit`, `.clear`, `.verify`, `.reopen`, `.void` | | replaced by the issue and route words | retired |

## 9. Risks and what not to build now

| Risk | Mitigation |
|---|---|
| Hidden-SQL cap: U1 adds a row into about 347 bytes of headroom | HSQL-S1 first; else U1 and U3 merge as one; the cap test's spare in every unit report |
| A chain of three hops through an issue traveler | Root subject rule, inspection subject rule, assignment refusal, evidence subject check; walk rows for each in U2 |
| Cross-module projection: `cur_quality_issue.stage` from route events | Deterministic in ledger order; a rebuild-equality test; the ready blocker reads on demand, not the projection |
| Two words for some acts (`quality.issue.void` and `route.traveler.void`; `sign` plus `route.step.confirm`) confuse grants | Stated beside each word in `access-words.yaml`; a walk proves one word alone is refused; demo people get explicit grants |
| Punch fold touches about 180 files | Command and surface names kept; U3 is a builder piece with a whole-module gate and the P2-PUNCH demo as acceptance |
| Speed: one traveler per punch item doubles events and joins | `stage` and `status` on the issue row; lists never compute steps per row; speed budget at release |

Not now: Audit records; the correspondence response clock and the Quality correspondence domain (P3-I1 T05; a later
unit once the owner wants client NCR letters); guest-link witness sign-off; party readers; `ReconfigureTraveler`;
`on_reject` and `tools` route keys; fine `route.sign.*` grants (row 9); assignment of issue steps (OQ9); offline
queueing beyond the raise draft; QSR trends and lake marts; photo slots with metadata; an ITP record or approval;
web pages beyond list and detail (step record and confirm use the RT-1 traveler pages); the `/raise ncr` thread
target; completions records (row 8).
