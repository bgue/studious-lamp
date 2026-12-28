# P2-QUAL Q3b: act on an issue's steps from the issue, with offers

## Deviations (round 2)
- A further line of a shown text starts with `... `, so that typed text cannot pose as a line of its own. Not asked.
- Fixed as well: an out-of-range number was never marked "(fails)". The shown form now uses
  `insp_rules.failed_questions`.
- `ReopenIssueStep.step` is no longer `required` in `kit.yaml`, so that an empty one gets the list of steps.
  `openapi.json` regenerated.
- An empty `step` on a sign lists only the steps that can be signed now. So a sole changed or unreadable step
  answers "none"; naming it gives the reason.
- `tests/kit/test_k6_conformance.py`: the "writes another stream" fixture now also answers with the unmoved
  version, as F5 asks. `module-kit.md`: two clauses for F4 and F5.
- The web and API double-send tests read `schema/fixtures` shipped routes and waive the steps before.
- Round 1, accepted: size, route handler edits (checks cut out, no rule changed), Reopen on a left-out step.

## Built
- Five commands (`kit.yaml`, `handlers/issue_steps.py`), offers on every screen (`issue_actions`, `ViewerAware`).
  What a signer is shown is in `handlers/issue_shown.py` (`issue_steps.py` would have passed 600 lines).
- Evidence is chosen by the server since the last confirm, refusal or added step, readable by the actor and by
  the evidence audience.
- No act guesses its step (D19). Every offer lists its steps as `name (key)` and carries `step` when there is one.

## Round 2 items and their tests (`quality/tests/test_issue_step_acts.py` unless said)
1. Changed form: `test_a_step_whose_form_changed_is_refused_and_recorded_again_not_signed` (returned, resent,
   voided; drawn before and after).
2. All or nothing: `test_a_long_answer_goes_on_over_further_lines_and_none_of_it_is_cut`,
   `test_each_kind_of_answer_says_what_is_there`,
   `test_an_answer_naming_a_record_the_signer_cannot_read_is_not_signed`,
   `test_more_than_twenty_lines_of_answers_are_signed_on_the_traveler`.
3. No guess: `test_no_act_guesses_its_step_even_when_one_fits`, `test_the_same_record_sent_twice_records_one_step`
   (also in `test_api_issue_sign.py`), `test_the_same_record_form_sent_twice_records_one_step`
   (`test_web_issue_page.py`), `test_a_refusal_drawn_for_one_step_never_refuses_another`,
   `test_a_reopen_says_whether_it_adds_the_step`.
4. F4: `test_issue_kit.py::test_an_offered_act_that_always_refuses_fails_a_record_without_states`; F5:
   `test_k6_conformance.py::test_an_excused_act_still_answers_with_the_record_s_own_version`.
5. Author named: `test_a_sign_covers_what_was_shown_and_no_newer_fact` ("by Rob").
6. `test_a_returned_form_is_not_taken_as_evidence`.
7. Not built (F6, `ConfirmStep` itself), as the spec says.

The reviewer's five probes were run at `6cc8b4e88` first: each defect reproduced.

## Mutants
Sentinel (no step offered) killed, 20 fail. 5/5 killed: changed form never seen (3), shown text cut at the first
line (4), empty step guessed (4), record and waive always refuse (12, `test_issue_kit.py`), conformance rule as
before for a record without states (1). No survivor.

## Gates (all at `80b4df688`, the last code change)
- `just check`: 0.
- `gate` quality, route, assign, confidentiality: PASS, 1669 passed, 4 xfailed.
- `gate tests/kit`: PASS, 357 passed.
- `gate` on the screen files of web, TUI, API, CLI (issue tests included), the scaffold and techreg conformance
  tests and `test_insp_s2_rules.py`: PASS, 1562 passed.
- `gate-pg` quality: PASS, 793 passed.
- `just pins`: PASS, 252 passed; hidden-sql headroom 13538.

## Open
- Two steps to sign whose lines together pass 20 get no Sign offer; naming one still works by API and CLI.
  Wrapping makes this more likely.
- Refuse, Waive, Record and Reopen carry the step, not the traveler version: a page drawn before a step was
  reopened and recorded again acts on the new attempt of that same step.
