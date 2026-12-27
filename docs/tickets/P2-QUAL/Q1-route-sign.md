# P2-QUAL Q1: `sign`, the ready-blocker seam, waive and add on signed steps, issue travelers kept out   kind: piece   review: full
Base `p2/register` with U1a merged. Branch `p2/register-q1`, worktree `/home/user/wt/register-q1`. Implementer: `builder`.
Beside: Q2, t2. Not beside G1 (route files). Ready once U1a merges.
Contract: ADR-0051 d3, d4, d6 with `ADR-AMENDMENTS.md`; PLANCHECK-r2 F3, F4, F14, F15.
Owner gates (before merge, not before start): route format `sign`; `TravelerSubject.blockers`; two access words.
Not touched: `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, the viewer pages of tl-web (owner's work).
Never edit `packages/tl-web/tests/test_web_imports.py`. Refresh no baseline, pin manifest or permission snapshot: list what is needed.

## Steps
1. `tl_schema/packages.py`: `StepDef.sign: str | None` (pattern `^[a-z][a-z_]*(\.[a-z][a-z_]*)+$`); `sign` moves from `UNBUILT_KEYS`
   to `BUILT_KEYS`. `tl_schema/lint.py`: drop `_UNBUILT_TEXT["sign"]`. Follow `tl-schema/tests/test_route_format.py` (8 and 6) and `tl-core/tests/test_routes.py`.
2. `tl_mod_schemareg/analysis.py`, rule `R008` (update the rule-list comments). Refuse, each with its own text:
   - route on `awp.ScopeItem` naming any sign: `routes: step {step} of a scope item route cannot name sign` (explicit: `awp.iwp.signoff` is a controller word);
   - word not in the access words, not of the module of `applies_to.record_type`, or `table_word` not `controller`:
     `routes: step {step} names a sign word that is not a controller word of its module`;
   - `sign` beside `inspection`: `routes: step {step} is signed by its inspection's verification and names no sign`.
3. `schema/settings/access-words.yaml`: `quality.ncr.disposition: controller`, `quality.issue.close: controller`; counts in
   `tl-core/tests/auth/test_access_words.py`. A test that demands a command per word: add the reasoned exception, list it.
4. `tl_core/modules.py`: `TravelerSubject.blockers: Callable[[Connection, Sequence[str]], Mapping[str, Collection[str]]] | None = None`
   (subject ids to the step keys that must wait). No viewer argument; the text carries no id, key or count. An error propagates (fail closed).
5. `tl_core/subject_chain.py`: `is_issue_traveler(conn, record_id)`: a traveler whose named subject (`named_subject`) is a
   `quality.Issue`, whatever the issue itself names (so one without `about_id` counts). `assign/handlers/offer.py` (`MSG_LONG_TRAVELER`)
   and `qr/service.py` `_issue` (`MSG_LONG_TRAVELER`) refuse `is_long_traveler or is_issue_traveler`.
6. route `errors.py`: `MSG_SIGN = "this step needs a sign-off word you do not hold"`, `MSG_LINKED = "this step waits for a linked record to be closed"`.
   `handlers/confirm.py`: `require_sign(conn, actor, scope, step)` (`holds_word` with module = the word's first part, word =
   `table_word(sign)`; `ForbiddenError(MSG_SIGN)`). `check_step` calls it for confirm and refuse, after the state checks and before
   the doer check; with `seen` given it also raises `RouteStateError(MSG_LINKED)` for a blocked key. So `ConfirmAssignment` has both.
7. `readiness.py`: `WHY_LINKED = "linked"`; one reader of the subject's blockers used by `views_of` and `check_step`;
   `effective_states(..., linked=())` keeps a blocked step `not_ready`. `handlers/step.py` `RecordStep`: `why == linked` raises `MSG_LINKED`.
8. `handlers/acts.py`: `WaiveStep` on a signed step calls `require_sign`; on a blocked step raises `MSG_LINKED`. `AddStep` on a signed step calls `require_sign`. The doer rule stays.
9. `views.py`: `steps_of` applies blockers once per subject type for the whole list (`Pinned` gains `subject_id`, `subject_type`;
   fill them in `views.py` and `assign/views.py`). `traveler_list` leaves out `subject_type = 'quality.Issue'` in rows and total; detail by key still reads.
   A web label map for `why`, if there is one, gains `linked` (not a viewer page).

## Tests (`quality/tests/test_issue_signs.py` with its own route package: `sign` on two steps; fake blocker by monkeypatching `subjects()`)
Each fails without its guard: confirm and refuse with `route.step.confirm` only give `MSG_SIGN`; with the quality word only, the command
word refuses; both pass. Waive a disposition without the word refused, with it allowed, by its doer refused. `AddStep` on a confirmed
signed step without the word refused. Blocked `close`: record, confirm and waive give `MSG_LINKED`, views show `linked`, lifted when the
blocker answers empty. Restricted root: every command and read by the lowest reader equals a missing id, blocked or not.
Offer and scan code refused for an issue traveler with and without `about_id`. The log and total omit it.
`schemareg/tests/test_route_publish.py`: the five `R008` refusals (unknown word, `user` word, other module's word, awp route, sign plus inspection).
The `co.acme.routes@1.0.0` route hash is unchanged.
## Mutants (sentinel plus 5)
`require_sign` out of `check_step`; waive skips it; waive skips the blocker; the awp refusal removed; offer guard back to `is_long_traveler` only.
## Stop
RT-1 hash or traveler fixture changes; a path outside the steps and generated files (`just gen`); a red gate that only a refreshed baseline or snapshot would turn green; hand-written production lines past 400.
## Gates
`just check`; `just gate packages/tl-schema/tests packages/tl-core/tests packages/tl-modules/route/tests packages/tl-modules/assign/tests packages/tl-modules/qr/tests packages/tl-modules/quality/tests packages/tl-modules/schemareg/tests tests/confidentiality tests/services tests/kit`;
`just gate-pg packages/tl-modules/route/tests packages/tl-modules/quality/tests packages/tl-modules/schemareg/tests`; `just pins`.
Report `docs/reports/P2-QUAL/Q1.md`, at most 60 lines.

## From the U1a review
Test on an issue traveler with a critical NCR and signed `disposition` and `close`: a controller without the sign word may not waive either; a holder may (O5), except on a step they did themselves.
Today no sign word exists, so any controller waives both: this piece closes the release stop D11.
