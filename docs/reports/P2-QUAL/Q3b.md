# P2-QUAL Q3b: act on an issue's steps from the issue, with offers

## Deviations
- Over 20 lines a Reopen offer lists bare keys, without "add" or "reopen" (round 3 item 3: "the keys only").
- A note with nothing to show is left out; a blank text answer says "not answered".
- A further line of a shown text starts with `... `, so that typed text cannot pose as a line of its own.
- Also fixed: an out-of-range number was never marked "(fails)" (`insp_rules.failed_questions` now decides).
- `ReopenIssueStep.step` is no longer `required`, so that an empty one gets the list. `openapi.json` regenerated.
- An empty `step` on a sign lists only the steps that can be signed now.
- `test_k6_conformance.py` fixture adapted for F5; `module-kit.md` two clauses (F4, F5).
- The web and API tests of the double send read the shipped routes in `schema/fixtures`.
- Round 1, accepted: size, route handler edits (checks cut out, no rule changed), Reopen on a left-out step.

## Built
- Five commands (`kit.yaml`, `handlers/issue_steps.py`), offers on every screen (`issue_actions`, `ViewerAware`).
  What a signer is shown is in `handlers/issue_shown.py` (`issue_steps.py` would have passed 600 lines).
- Evidence is chosen by the server since the last confirm, refusal or added step, readable by the actor and by
  the evidence audience.
- No act guesses its step (D19). Every offer lists its steps as `name (key)` and carries `step` when there is one.

## Tests (`quality/tests/test_issue_step_acts.py` unless said)
Round 2
1. `test_a_step_whose_form_changed_is_refused_and_recorded_again_not_signed`
2. `test_a_long_answer_goes_on_over_further_lines_and_none_of_it_is_cut`, `test_each_kind_of_answer_says_what_is_there`
3. `test_no_act_guesses_its_step_even_when_one_fits`, `test_the_same_record_sent_twice_records_one_step` (also API),
   `test_the_same_record_form_sent_twice_records_one_step` (web),
   `test_a_refusal_drawn_for_one_step_never_refuses_another`
4. `test_an_offered_act_that_always_refuses_fails_a_record_without_states` (`test_issue_kit.py`),
   `test_an_excused_act_still_answers_with_the_record_s_own_version` (`tests/kit`)
5, 6. `test_a_sign_covers_what_was_shown_and_no_newer_fact`, `test_a_returned_form_is_not_taken_as_evidence`

Round 3
1. Stale page: `test_a_page_drawn_before_the_step_was_recorded_again_writes_nothing` (Refuse, Waive),
   `test_a_record_form_drawn_before_a_refusal_writes_nothing` (web)
2. One line: `test_typed_text_stays_on_its_line_and_inside_its_quotes`; lines apart on CLI and API in
   `test_a_sign_needs_the_version_that_was_read`
3. `test_forty_steps_with_long_names_leave_every_offer_readable`
4. `test_a_text_with_nothing_to_show_says_not_answered`
5. `test_steps_that_do_not_fit_together_are_signed_one_after_another`

The reviewer's probes were run before each round's fixes and reproduced the defects. `test_p6`'s
`test_f1_two_facts` fails on its own setup (the resend names no subject); `test_p7` covers the case.

## Mutants (round 3; round 2: sentinel and 5/5 killed)
Sentinel (no step offered) killed, 31 fail. 3/3 killed: stale page not refused (6), typed text not quoted (8),
no offer when the steps do not fit together (2). No survivor.

## Gates (all at `a3f393b90`, the last code change)
- `just check`: 0.
- `gate` quality, route, assign, confidentiality: PASS, 1680 passed, 4 xfailed.
- `gate tests/kit`: PASS, 357 passed.
- `gate` on the screen files of web, TUI, API, CLI (issue tests included), the scaffold and techreg conformance
  tests and `test_insp_s2_rules.py`: PASS, 1563 passed.
- `gate-pg` quality: PASS, 815 passed.
- `just pins`: PASS, 252 passed; hidden-sql headroom 13538.

## Open
- Reopen takes no `traveler_version`, as the spec says.
