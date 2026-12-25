# P2-QUAL U2c: one depth rule for every subject link (built; one chain still open)

**Open:** a constraint raised on a constraint. `tl_core/constraints/handlers.py:438` accepts any readable record but a
form submission. With a restricted root R: constraint on R is hidden, a constraint on that constraint is readable
(probed: `is_hidden` False for a plain user). Not in Allowed paths. Proposed: refuse a `core.Constraint` subject there
(`require_depth(conn, subject_id, room=2, ...)`, or a type test).

**Deviations:** (1) two more writers got the check: reinspection and the punch items of a failed inspection answer
(`quality/handlers/inspection.py:313,385`); so an old too-deep inspection cannot record a failing answer or be
reinspected. (2) `docs/runbooks` has no permit page; the line is in `forms.md`. (3) Tests changed where they used a now
refused link (below). `SUBJECT_LINKS`, the hidden statement, viewer code, snapshots and baselines are unchanged.

## Writers of a subject link
| Command (file under `packages/tl-modules/*/src`) | Column | Verdict |
|---|---|---|
| `RequestPermit` (`permits/handlers/permit.py:284`) | permit `for_record_id` | checked, room 0 |
| `ApplyIsolation` (`permits/handlers/isolation.py:129`) | `point_record_id` | checked, room 1 |
| `IssueIntakeCode` (`forms/handlers/intake.py:191`) | `context_id` | checked, room 0 |
| scan code issue, rotate (`qr/service.py:148`) | `target_id` | checked, room 1 |
| `PlanInspection` (`quality/handlers/inspection.py:174`; also from a fragment and gate inspections) | `subject_id` | checked, room 1 |
| `ReinspectInspection` (`:385`), failed `RecordInspectionResult` (`:313`) | `subject_id`, `source_id` | checked, room 1 |
| `SaveFormDraft`, `SubmitForm` (`forms/subject_depth.py:52`) | `subject_id` | checked, room 1 |
| `RaisePunchItem` (`quality/handlers/punch.py:229`) | `source_id` | proven 0: every link type and constraint refused |
| raise requisition (`requisitions/handlers/requisitions.py:312`) | `for_record_id` | proven 0: IWP or CWP |
| approve requisition (`:418`) | `requisition_id` | proven 1: the requisition above |
| `RegisterScaffold`, scaffold inspections | `for_record_id`, `scaffold_id` | proven: copied from the request (IWP, CWP) |
| `RegisterModel`; revision, scope, viewpoint | `document_id`; `model_id` | proven: a document; a model (1 hop) |
| `CreateTraveler(s)` (`route/handlers/create.py:128`) | `subject_id` | U2a depth rule |
| `OfferAssignment` (`assign/handlers/offer.py`) | `traveler_id` | U2a long-traveler guard |
| `RecordGasTest` (`permits/handlers/gas_test.py`) | `permit_id` | never refused (safety) |
| public intake receive (no command here) | `code_id` | a new code has context depth 0; old codes: known limit |

## Link columns that can change after creation
Only a submission's `subject_id` (draft save, resubmission): `chain_depth` counts a submission as at least 2. No command
changes a model's `document_id`, a scope, viewpoint, permit, isolation, punch source, requisition or traveler subject
(the requisition projector would accept `for_record_id` in a revision; no command sends it). `quality.Issue` (U1a) must
be looked at when its row lands.

## Refused links found in flows and tests
- No seed or demo found by reading (their targets: IWP, CWP, tag, document, letter, traveler). Demos were not run.
- `tests/services/test_long_traveler_guards.py`: a permit and an intake code on a long traveler's subject (it names a
  record), and a form about a long traveler, were accepted by U2a; they now assert the refusal.
- `tests/confidentiality/test_qr_rows.py:189`: a code on a submission about a punch item (fake card provider; no real
  one). It tests the statement's limit, so it now asserts the refusal and builds the code with the guard off.
- `forms/tests/test_subject_depth.py`: patches `subject_chain.link_rows`. A traveler that is not long now counts 0, so
  a form about an inspection of a scope item's traveler or about its assignment is accepted (the traveler has the class).

## Tests and gates
- `tests/confidentiality/test_subject_depth.py`; the techreg lint bounds each row by its writer's room and fails without.
- `just check` exit 0. `just gate`: permits 634, qr 95, forms 505, quality 255, techreg 512, services 747, kit 319.
- `just gate tests/confidentiality`: 702 passed, 4 xfailed, 1 failed (the qr row above); after its change the file: 5
  passed. The directory was not run again.
- `just gate-pg` (new test file and traveler guards): 78 passed.
- Also: models 613, route 271, assign 67, requisitions 52, scaffold 163, awp 435 (2 skipped); files using the writers in
  api 471, cli 15, mcp 24, tui 112, web 113, core 259, tests/api 10. Not run: full suite, `just pins`, demos.

## Mutants (SQLite, new file and traveler guards, each restored)
Sentinel (`require_depth` never refuses): 13 failed. 5/5 killed: permit room 1 (3 failed), constraint counted 0 (1),
second document ignored (2), traveler counted by its subject (3), rotate unguarded (1).
