# Report — P2-RT1-T2b

Branch: `p2/rt1-t2b-web-offer-accept-done`   Commit: the final commit on the branch (`git log -1`); the second attempt adds one commit on top of `3fc5626a1`

## Deviations
(1) Second attempt, per review: test 4 now reads the new `Assignment.Offered` event. It asserts the lines are exactly `[{kind: step, traveler_id: world.open_traveler, step_key: embeds}]`, `offered_by == user:uma`, and the `HX-Redirect` ends with `world.key(<new assignment>)`. The forged `offered_by=user:dora` case now asserts the new event's `offered_by` is `user:uma`. No production code changed in this attempt.
(2) The offer page follows orchestrator decision D39, not the ticket's Acceptance text: the page lists every ready step with no inspection (the `assignment_key is None` filter is removed in `offer_page`), and test 3 expects `formwork`, `rebar`, `embeds` on `w.open_traveler`. The duplicate is refused on POST by the command (`MSG_STEP_ON_ASSIGNMENT`), asserted in test 3.
(3) The commit trailer names Claude Haiku 5.5, the model I run as. The workflow text asked for "Sonnet 5.5", which is not my model.

## Changed files
- `packages/tl-web/tests/test_web_assignment_acts.py` — new helper `offered(world)` (Assignment.Offered events by stream id, payload parsed); test 4 and the forged-field test read the new event; `import json` added.
- `docs/reports/P2-RT1/T2b.md` — this report.

Unchanged in this attempt: `pages/assignment_acts.py`, `templates/offer.html`, `tests/walk.py` (four `NO_RECORD_TEXT` rows under `# --- P2-RT1 T2b rows`), and the first attempt's D39 change in `3fc5626a1`.

## Commands and output
```
$ uv sync --all-packages
(exit 0)
$ uv run pytest -q packages/tl-web/tests/test_web_assignment_acts.py
7 passed in 22.48s
$ just check
uv run python dev/tools/check_licences.py
licences ok
(exit status not captured: the run was piped through tail; the last step printed "licences ok")
$ just gate packages/tl-web/tests/test_web_assignment_acts.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py
part 1: exit 0, 104 passed in 404.58s (0:06:44)
gate: no memory cap (systemd-run unavailable)
gate: PASS
```

## Tests
- `test_web_assignment_acts.py::test_uma_offers_embeds_and_the_offer_is_one_event_with_one_line` — status, one new `Assignment.Offered` whose lines are exactly the embeds step on the open traveler, `offered_by` user:uma, `HX-Redirect` ends with the new assignment key.
- `test_web_assignment_acts.py::test_a_forged_field_changes_nothing_and_a_bad_token_is_refused` — the forged `offered_by=user:dora` produces a new event whose `offered_by` is user:uma; no token or a wrong token is 403 `csrf_refused`; count unchanged.
- `test_web_assignment_acts.py::test_the_offer_page_lists_the_steps_that_can_be_offered_and_no_actor_id_as_text` — three ready steps on the open traveler; duplicate `formwork` refused by the command (D39).
- The other tests in the file are unchanged and pass.

## Learnings (proposed)
- `TravelerDetail.steps[*].assignment_key` is filled only from `cur_route_traveler_step.assignment_id`. `OfferAssignment` does not write that column, so a step already on an open offer reads with `assignment_key=None`. This is the gap D39 records; the command is the only guard.
- `just check | tail` hides the exit status; run it unpiped to capture it.

## Open questions / Blocked
None. The D39 gap remains open at the orchestrator level (the DEFERRED row); it does not block this ticket.
