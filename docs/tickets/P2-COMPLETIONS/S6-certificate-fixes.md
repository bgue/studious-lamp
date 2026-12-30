# P2-COMPLETIONS-S6 — fixes of the wave review: waiver, sheets, route, lists

Status: ready | kind: piece | review: full (security) | Branch: `p2/register-comp-s6`
Source: wave security review W4 of `c5587acaf..a9dfb2ebb`. Probes with proofs: `/tmp/claude-0/w4sec/test_w4_*.py`.
Paths: C = `packages/tl-modules/completions`, R = `packages/tl-modules/route`. Stop at 130 added lines in `src`.

## 1. F1, F2: a certificate step is waived only after it was recorded
`R` `handlers/acts.py` `check_waive`: a step with a sign word on a traveler of a `completions.System` whose current attempt has
no fact is refused: `RouteStateError`, new text `MSG_WAIVE_UNDONE` = `this step is recorded before it can be waived`. After
the sign word and the linked hold, before the doers. Other subjects and steps without a sign word do not change. Do not hold
a READY step in `blockers`: the new walkdown could then not be recorded.
Tests: walkdown "no", refused, waived at attempt 2 by the same person: refused, then "yes" recorded and waived: allowed; `mc`
never recorded: waiver refused. Tests that waive `mc` unrecorded today record it first.

## 2. F4: a sheet belongs to its traveler and stands when it is confirmed
a) `R` `handlers/step.py` `_names_subject`: on a traveler of an `engineering.Tag` the sheet is about the traveler or its
   subject, as on a `completions.System`. The web gives the same list: `tl_web/pages/{travelers,steps}.py`, `only=` for both
   types, one shared test of the type.
b) The confirm check in `R` `handlers/confirm.py` (also reached by `ConfirmAssignment`): the sheet of the attempt's newest
   fact is `Submitted` or `Accepted`, else `RouteStateError`, new text `MSG_SHEET_ENDED` = `a check sheet of this step was
   returned or voided; refuse the step and record it again`. After the check that the confirmer reads the evidence, so it
   tells nothing new. For every traveler. Refuse and waive do not ask it. The status words exist as `SHEET_STANDS` in
   completions `names.py`; route may not import completions, so define them in route and let completions import them.
A sheet voided or returned after the confirm is an owner question (Q41): build nothing for it.
Seed, simulator and demo data that record a tag's step with another record's sheet are corrected at their source. If product
code of another module does it on purpose, stop and report.

## 3. F5: a turnover route without a signed step makes no subsystem
`C` `handlers/create.py` `adopted_route`: `KitRuleError`, new text `MSG_NO_SIGN` = `a turnover route needs a step with a sign
word`. No R008 change.

## 4. F7: a subsystem the lowest viewer does not read holds its own traveler only
`C` `holds.py` `blockers`: instead of raising for the whole list, a system missing from the lowest viewer's read holds every
step a signature is on (`signed_steps`), found by the CURRENT viewer's `travelers_of` (outside `use_viewer(_LOWEST)`). A
traveler the current viewer does not get either: raise as now. The other systems of the call get their normal answer.
`checks_of` does not change. Tests with a `ConfidentialSource` on `completions.System`, a cleared reader: `/travelers`,
`/travelers/{key}` of `mc`, `/assignments/{key}` and `/my-work` answer 200, `mc` waits, confirm is refused with `MSG_LINKED`;
a reader without clearance finds nothing of it.

## 5. F8: no key of a subsystem the caller does not read
`C` `handlers/members.py` `_require_free`: when the other subsystem is hidden from the caller, new text `MSG_IN_OTHER` =
`{number} is already in another subsystem`. Same for `propose_members`.

## Rules
- The class filter (`tl_core.confidentiality`) on every read; ledger order, never clocks; each guard has a test that fails
  without it; SQLite and Postgres.
- New texts are added to `docs/reference/completions.md` (Refusals) and nowhere else in docs.
- No schema, event, word, API or MCP signature change. No baseline or permission snapshot edit.
- Allowed: `R/{src,tests}`, `C/{src,tests}`, `packages/tl-web/src/tl_web/pages/{travelers,steps}.py`,
  `packages/tl-web/tests/test_web_record_evidence.py`, `tests/confidentiality/`, seed, simulator, demo and test data that
  break rule 2a, `docs/reference/completions.md`, `docs/reports/P2-COMPLETIONS/S6.md`, `just gen` and pin manifest output.
  Not the model or drawing viewers, not `packages/tl-web/tests/test_web_imports.py`.

## Gate
`just check`; `just gate` on route + completions + `tests/confidentiality`; then assign; then `packages/tl-web/tests/test_web_record_evidence.py`;
`just gate-pg` on completions and route; `just pins`; `just demo P2-COMPLETIONS`; `tests/tools` when seed or simulator changed.

## Review round 1 (2026-12-30), fixed by the orchestrator
- N1 MD: a sheet returned and sent again after the record was confirmed, about another tag and with other answers. F4b also
  asks for a later `Submission.Submitted`, `Returned` or `Voided` of the newest fact's sheet; the text says "sent again".
- N2 LO: a signed step that its `when` leaves out satisfied F5. Only steps a subsystem's traveler takes are counted.
- N3 LO, older: in `docs/build-spec/DEFERRED.md`.
