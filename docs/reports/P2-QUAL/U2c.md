# P2-QUAL U2c: one depth rule for every subject link (built; one chain still open)

**Fix round 1:** the chain that was open (a constraint on a constraint) is closed; no chain found open in a new write.
`RaiseConstraint` and the module function share `_raise`, which now refuses a subject deeper than 2 hops
(`a constraint cannot name that record`): constraint on a constraint, on a scope or viewpoint with its own document.
A failed result is never refused (known limit beside `RecordGasTest`). A chain with no record of a classed type
counts 0. Stricter than the spec's wording: a classed record anywhere in the chain keeps the count, not only at its
end, because the statement can land on it (a test plants one; no installed link row needs it today).

**Deviations (build):** reinspection got the check too; no permit runbook exists, the line is in `forms.md`; tests that
used a now refused link changed (below). `SUBJECT_LINKS`, hidden statement, viewer code, baselines unchanged.

## Writers of a subject link
| Command (file under `packages/tl-modules/*/src`) | Column | Verdict |
|---|---|---|
| `RequestPermit` (`permits/handlers/permit.py:284`) | permit `for_record_id` | checked, room 0 |
| `ApplyIsolation` (`permits/handlers/isolation.py:129`) | `point_record_id` | checked, room 1 |
| `IssueIntakeCode` (`forms/handlers/intake.py:191`) | `context_id` | checked, room 0 |
| scan code issue, rotate (`qr/service.py:148`) | `target_id` | checked, room 1 |
| `PlanInspection` (`quality/handlers/inspection.py:174`; also from a fragment and gate inspections) | `subject_id` | checked, room 1 |
| `ReinspectInspection` (`:385`) | `subject_id` | checked, room 1 |
| failed `RecordInspectionResult` | `source_id` | never refused (safety) |
| every constraint raise: command, `raise_constraint` (awp readiness), seed (`core/constraints/handlers.py`) | `subject_id` | checked, room 2 |
| `SaveFormDraft`, `SubmitForm` (`forms/subject_depth.py:52`) | `subject_id` | checked, room 1 |
| `RaisePunchItem` (`quality/handlers/punch.py:229`) | `source_id` | proven 0: every link type and constraint refused |
| raise and approve requisition (`requisitions/handlers/requisitions.py:312,418`) | `for_record_id`, `requisition_id` | proven: IWP or CWP, then the requisition above |
| `RegisterScaffold`, scaffold inspections; `RegisterModel`, revision, scope, viewpoint | copied or `document_id`, `model_id` | proven: IWP, CWP; a document; a model (1 hop) |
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
- No seed or demo found by reading. Demos were not run.
- `tests/services/test_long_traveler_guards.py`: a permit and an intake code on a long traveler's subject (it names a
  record), and a form about a long traveler, were accepted by U2a; they now assert the refusal.
- `tests/confidentiality/test_qr_rows.py:189`: a code on a submission about a punch item (fake card provider). It
  tests the statement's limit, so it asserts the refusal and builds the code with the guard off.
- `forms/tests/test_subject_depth.py`: patches `subject_chain.link_rows`. A traveler that is not long counts 0.
  Round 1 (F3): its chains ended at an IWP, so nothing could be hidden: the fixture's context is now a letter, the
  item of a code with no context counts 0, and the synthetic IWP chain counts 0 until IWPs are patched classed.
- Round 1 (F3): `quality/tests/test_inspection_commands.py` planned over an IWP expected a refusal; it now refuses over a
  letter and accepts over the IWP (no record of that chain can be restricted).
- Round 1 (F2): the old-deep-inspection test now records the failure and its punch item.
## Tests and gates (round 1)
- New in `tests/confidentiality/test_subject_depth.py`: the constraint writer in the refusal and hidden-id cases;
  constraints on a gas test, an inspection of a punch item, a plain viewpoint; the module raise; unclassed ends (IWP,
  CWP, tag; work orders) and the letter refusals; a planted classed record mid-chain; the pin of unclassed types.
- `just check` exit 0. `just gate`: confidentiality 721 passed 4 xfailed; services 747; permits 634; qr 95; forms 506;
  quality 255 (first run 254 and the flip above); techreg 519; requisitions 52; route 271; awp 435 (2 skipped); core
  constraint and channel files 195; api 18, cli 2, sim 14 constraint files. `just gate-pg`: depth and traveler 91,
  forms 20, inspection commands 46. Not run: full suite, `just pins`, demos, models, assign, scaffold, kit.
## Mutants (SQLite, each restored)
Sentinel (`require_depth` never refuses): 17 failed, and 5 in the forms file. 5/5 killed: constraint room 4 (4 failed),
only the end record counted (1), a cut-off chain zeroed (1, forms), children left out (1), failed answer checked (1).
Build round: sentinel and 5/5 (permit room 1, constraint counted 0, second document, traveler, rotate).
