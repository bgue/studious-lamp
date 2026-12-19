# Report — P2-RT1-T2b

Branch: `p2/rt1-t2b-web-offer-accept-done`   Commit(s): the implementation and this report, one commit (`git log -1`)

## Deviations
BLOCKED on one acceptance test (see Open questions). Other deviations, minor:
(1) the commit trailer names Claude Haiku 5.5, my own model; the workflow text said Sonnet 5.5.
(2) the offer page and the test share one world helper, `WalkWorld` from `tl_mod_assign.walk_world`, which the ticket's context list does not name; I read only its method names with grep, not the file.
(3) `ruff format` ran on the three touched Python files after the first draft (format only).

## Changed files
- `packages/tl-web/src/tl_web/pages/assignment_acts.py` — four routes: accept, done (POST), offer page (GET), offer (POST); all via `run_command`, guard `assign.view`, csrf on every POST
- `packages/tl-web/src/tl_web/templates/offer.html` — the offer form (select, two dates, shift, place, one checkbox per ready step, hidden csrf), or "No step can be offered now."
- `packages/tl-web/tests/test_web_assignment_acts.py` — 7 tests (SQLite): accept/refusals, done, offer page, offer and its refusals, forged field and csrf, restricted-line walk and agent 401
- `packages/tl-web/tests/walk.py` — four `NO_RECORD_TEXT` rows under the `T2b` line, nothing else
- `docs/reports/P2-RT1/T2b.md` — this report

## Commands and output
```
$ just check
... (ruff, format, pyright, codegen drift, openapi --check/--compat, licences)
licences ok
exit=0
$ just gate <6 ticket files>
part 1: exit 1, 1 failed, 103 passed in 321.83s (0:05:21)
FAILED packages/tl-web/tests/test_web_assignment_acts.py::test_the_offer_page_lists_the_steps_that_can_be_offered_and_no_actor_id_as_text[sqlite]
gate: FAIL
$ uv run pytest packages/tl-web/tests/test_web_assignment_acts.py -q
1 failed, 6 passed
E  AssertionError: assert ['formwork', ...ar', 'embeds'] == ['embeds']
```
The other five gate files (`test_web_csrf`, `test_web_imports`, `test_web_auth`, `test_declared_dependencies`, `test_web_confidentiality_walk`) pass inside the 103.

## Tests added
- `test_web_assignment_acts.py::test_the_assignee_accepts_and_a_second_person_or_a_second_accept_is_refused` — passes
- `::test_done_needs_both_lines_recorded_then_marks_the_assignment_done` — passes
- `::test_the_offer_page_lists_the_steps_that_can_be_offered_and_no_actor_id_as_text` — FAILS (see Blocked)
- `::test_uma_offers_embeds_and_the_offer_is_one_event_with_one_line` — passes
- `::test_the_offer_refusals_are_status_lines_and_change_nothing` — passes (formwork, window, unknown assignee, no step)
- `::test_a_forged_field_changes_nothing_and_a_bad_token_is_refused` — passes
- `::test_the_restricted_line_answers_as_a_missing_key_and_the_agent_is_refused` — passes (hidden equals missing on four routes, dora and ada read the offer page, agent 401)

## Learnings (proposed)
- `TravelerDetail.steps[*].assignment_key` (route `_STEPS_SQL`) is filled only from `cur_route_traveler_step.assignment_id`. `OfferAssignment` does not write that column; the open-line check lives in the assignment line table (`_OPEN_LINE_SQL` in `handlers/offer.py`). So a step offered by `OfferAssignment` shows `assignment_key=None` on the traveler read. The offer command still refuses a second open offer of the same step, but a read-side filter cannot see it.

## Open questions / Blocked
**Blocked: the ticket's offer-page rule cannot hold on the merged reads.** The ticket says the page lists a ready step only when `assignment_key is None`, and its test 3 expects `w.open_traveler` (formwork and rebar offered by `OfferAssignment`) to list only `embeds`. The merged `TravelerDetail` reports `assignment_key=None` for those steps, so the page lists all three. The command still refuses the duplicate on POST (`MSG_STEP_ON_ASSIGNMENT` is tested and passes).

Options for the supervisor, none taken by me:
(a) the route read (`tl_mod_route/views.py` `_STEPS_SQL`) also joins open assignment lines for each step, which is outside this ticket's allowed paths;
(b) `OfferAssignment` also writes `assignment_id` on the step rows, a handler change in `tl_mod_assign`, also outside;
(c) the test expectation for `w.open_traveler` is changed to all three steps, which the ticket does not allow me to do.

I left the filter and the test as the ticket writes them; the failing test is not skipped or weakened. Status is blocked until one of these is chosen.
