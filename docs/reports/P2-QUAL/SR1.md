# P2-QUAL SR1: fixes of the wave security review

Code at `24a01934b` (base `p2/register-q3b` a602bcbe8). Not pushed. About 130 production lines.

## Deviations
- Existing tests moved by the rules (list below); none skipped or weakened.
- `just gen` changed `_kit.py` and `openapi.json` (the `EditIssue` doc text). No baseline, pin manifest or permission snapshot refreshed.
- `inspection._first_of` is now `first_of` (read by the raise). Gates were run through one script, one heavy run at a time.

## Items and tests (quality tests in `test_issue_wave_fixes.py` unless named)
1. F1 `_require_not_beside`: `an_issue_is_not_raised_beside_another`, `the_traveler_of_a_void_issue...`,
   `the_traveler_and_gate_of_another_record_are_raised_against`, `test_issue_reinspection::an_issue_is_not_raised_against_a_gate_of_an_issue`,
   API `test_api_issue_sign` and MCP `test_issue_tools` (by proposal). `("quality.Issue", TRAVELER)` left `ALLOWED`.
2. F2 `require_signed_before` (check_step with `seen`, check_waive): before = `after` followed to the end plus earlier gates.
   `close_is_not_signed_before_what_it_closes` (issue command, `ConfirmStep`, offers, free refusal), `a_reopened_disposition...`,
   `a_whole_ncr_is_waived_in_route_order`, `the_last_act_on_each_shipped_quality_route_is_on_close` (and no `sign` in `co.acme.routes`),
   `the_steps_before_are_followed_through_left_out_steps`, assign `an_assigned_signed_step_is_confirmed_only_after_what_it_signs`.
3. F3 `complete_after_gate` refuses `MSG_HELD`: `a_held_gate_is_not_passed_until_the_hold_is_lifted` (qsr, gate only, reinspection),
   `a_rejecting_result_on_a_held_gate_is_free`, route `test_gate_last::a_held_last_gate...` (credit stored after the lift).
4. F4 `_require_no_skipped_step` (`configure_steps`): `an_edit_that_needs_a_left_out_step...`, `...route_that_no_longer_loads_is_as_before`.
5. F5 `_since`: `a_verification_sent_before_the_correction_is_not_taken`.
6. F6 form line "by X, proposed by Y": `a_form_an_agent_proposed_says_so`.
The reviewer's probes w1, w2, w3, w6 were run on the unfixed tree and showed F1 to F5 (`/tmp/claude-0/qsr/probes-before.log`).

## Existing tests moved, and by which rule
- F1: `test_issue_commands::the_root_is_the_end_of_the_chain...` (the raise on a traveler is now refused),
  `test_issue_hold::...never_classed_above_it` (that parent dropped), `tests/confidentiality/test_issue_depth.py`.
- F2: `test_issue_hold::a_close_signed_before_the_car...` runs on routes whose `close` names no `sign`
  (a signed `close` can no longer come early). `test_issue_step_acts`: the Waive list of a new NCR is `disposition, correct`;
  the two-steps-to-sign and held-waive tests use `plain_site` (no `sign` on `verify`, `close`).
- F4: `test_issue_commands::an_edit_changes_fields...` raises the issue as major.

## Mutants (wave fixes, reinspection, step acts)
Sentinel (form line prefix) 3 failed. 5 of 5 killed: beside check dropped (4), order check in `check_step` dropped (2),
held check dropped (3), left-out set emptied (1), `after` mark dropped from `since` (1).

## Gates at `24a01934b`
- `just check`: passed.
- `just gate` quality, route, assign, tests/confidentiality: 1700 passed, 4 xfailed.
- `just gate tests/kit`: 357 passed. Issue, assignment, traveler tests of API, CLI, TUI, web, MCP: 156 passed.
- `just gate-pg` quality, route: 1435 passed, 1 skipped. `just pins`: 252 passed.
- Demos P2-RT1, P2-INSP, P2-PUNCH, P2-REGISTER: passed on SQLite and Postgres.

## Open
- One `ConfirmAssignment` holding a signed line and a line before it is refused even in route order (lines are checked before
  any is written). A company route on `techreg.Item` may name `sign` and takes assignments, so it can be reached; the way out
  is `ConfirmStep` per line in order, which leaves the assignment in Done. In `DEFERRED.md`, with the two other limits
  (F5 mark counts direct `after` steps only; a held gate of a route that no longer loads).

## Round 2 (code at `c95432dc7`)
F7 chain that names an issue, F8 a gate follows every earlier step, F9 the agent stays named after a resend; each failed first.
Moved: `test_issue_commands::a_constraint_is_never_in_the_chain` (F7: the beside text first, then that rule taken out), and the
round 1 test of `steps_before` (F8: a gate follows the plain step before it).
Mutants: sentinel 5 failed; F7 3, F8 2, F9 1 failed (3 of 3 killed).
Gates: check passed; quality, route, assign, confidentiality 1705 passed, 4 xfailed; API and MCP issue tests 11 passed;
`gate-pg` quality, route 1445 passed, 1 skipped; demo P2-RT1 passed on SQLite and Postgres.

## Learnings (candidate)
- A rule on the order of signatures makes a signed last step the only completing act; tests of "signed early" need an unsigned step.
