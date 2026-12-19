# Report — P2-RT1-T2c

Branch: `p2/rt1-t2c-web-confirm`   Commit(s): see `git log -2` (code, then this report)

## Deviations
(1) The ticket's case 4 says a *corroborating* fact makes the view stale. The command does not do that: `check_seen` refuses only a fact that differs (quantity or lot) from every fact seen. `formwork` and `rebar` take no quantity or lot, so the stale test uses a `pour` line (quantity 12) on a verified-gate traveler (helper `pour_done`). (2) Doer text: the assign confirm runs the route's checks as well as its own. For `rob` (assignment doer) the assign text `MSG_DOER` comes back; for `uma` (a step doer, not the assignee) the route's `MSG_DOER` comes back. Both are asserted as the command gives them. (3) Context: I read more than the six listed files (`forms.py`, `record.py`, `webroute.py`, `auth.py`, both conftests, `walk_world.py`, the stub pages `steps.py`/`travelers.py`) to find the page and test patterns; no file outside Allowed paths was changed. (4) The T1a/T1b/T2a/T2b pages are only stubs on this branch, so the web test builds its own app over `WalkWorld`'s ledger (no shared web fixture exists yet).

## Changed files
- `packages/tl-web/src/tl_web/pages/assignment_confirm.py` — GET and POST `/p/{project}/assignments/{key}/confirm`; POST builds `ConfirmAssignment` from the server's reads and the form's `attempt_<n>`/`seen_<n>` only, runs it through `run_command`
- `packages/tl-web/src/tl_web/templates/confirm.html` — the lines (step, traveler key, state, quantity, "done by N", "the facts disagree", done_at), one form, hidden inputs only for ids
- `packages/tl-web/tests/test_web_assignment_confirm.py` — 15 cases (sections 1 to 7 of the ticket)
- `packages/tl-web/tests/walk.py` — two `NO_RECORD_TEXT` rows under `# --- P2-RT1 T2c rows`

## Commands and output
```
$ uv sync --all-packages                 (done, no change to uv.lock)
$ uv run pytest packages/tl-web/tests/test_web_assignment_confirm.py -q
15 passed in 44.04s
$ just check
0 errors, 0 warnings, 0 informations
licences ok                              exit 0
$ just gate packages/tl-web/tests/test_web_assignment_confirm.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py
part 1: exit 0, 112 passed in 367.93s
gate: PASS                               exit 0
```

## Tests added
- `test_the_controller_sees_each_step_line_and_confirms_what_was_seen`: dora sees two lines, "done by 1", hidden ids equal the ledger's; posting them confirms, HX-Redirect set, both steps confirmed
- `test_an_assignment_not_yet_done_shows_no_form_and_a_forced_post_is_refused`: "not waiting", no form; forced POST refused with `MSG_STATE`, ledger unchanged
- `test_the_doer_and_the_assignee_are_refused`: rob without words (access refusal); rob with both words (assign `MSG_DOER`)
- `test_a_doer_who_holds_both_words_is_refused_as_a_doer`: uma, both words, route `MSG_DOER`
- `test_a_controller_with_only_the_assign_word_is_refused_for_both_words`: `cfm` with assign superuser only, `MSG_BOTH_WORDS`
- `test_a_stale_view_is_refused_and_a_fresh_one_confirms`: pour view, a disagreeing fact, `MSG_FACT_CHANGED`; fresh view confirms
- `test_a_forged_traveler_or_step_is_ignored_and_the_server_reads_its_own`
- `test_a_missing_or_non_number_field_answers_the_fixed_text` (2 cases)
- `test_no_token_or_a_wrong_one_is_refused_as_csrf`
- `test_the_page_carries_no_record_id_and_no_actor_string`
- `test_a_restricted_assignment_answers_as_a_missing_one_to_a_plain_reader` (GET and POST, `assert_hidden_equals_missing`)
- `test_a_controller_and_the_admin_read_the_restricted_confirm_page` (dora, ada)
- `test_an_agent_token_behind_the_cookie_is_refused` (401)

## Learnings (proposed)
- `check_seen` (route confirm) refuses only a fact that disagrees with a seen one. A corroborating fact never makes a view stale; a stale-view test needs a step with a quantity or a lot.
- Assign confirm runs route's confirm checks too, so the doer text for a step doer who is not the assignee is route's `MSG_DOER`, not assign's.
- Within a route, a plain fact by a non-assignee cannot carry `assignment_id` (refused "that assignment does not give this person this step").

## Open questions / Blocked
none
