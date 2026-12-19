# Report — P2-RT1-T2c (second attempt)

Branch: `p2/rt1-t2c-web-confirm`   Commit(s): `git log` (first attempt 5ce1b9a12, this fix commit after it)

## Deviations
(1) Review F1 (fixed): the Quantity column took `LineRow.qty`, which is the planned text and None for step lines, so the page printed "None". It now takes `StepRow.quantity` and `StepRow.unit` of the matching step, and the template prints an empty cell for None. Case 4 asserts the recorded 12 on the pour line is in the page and "None" is not. (2) Review F2 (fixed): case 1 now checks each row's step name, traveler key, step state, quantity cell, "done by 1" and a filled done_at cell, against the read's own values. (3) The rebar step's display name is "reinforcement" (`StepRow`/`LineRow` name), not "rebar", so the case 1 name check uses the read's names and the set `{formwork, reinforcement}`. The page shows the name as the read gives it; nothing else changed. (4) Stale view (first attempt, unchanged): the command does not treat a corroborating fact as stale; `check_seen` refuses only a fact that differs from every seen one, so case 4 uses a pour line (quantity 12) on a verified-gate traveler. (5) Doer text (first attempt, unchanged): assign confirm runs the route's checks as well; `rob` gets assign's `MSG_DOER`, `uma` gets route's `MSG_DOER`. (6) Context (first attempt, unchanged): more files were read than the six listed, to find page and test patterns; no file outside Allowed paths changed.

## Changed files
- `packages/tl-web/src/tl_web/pages/assignment_confirm.py` — quantity and unit from `StepRow` (fix F1)
- `packages/tl-web/src/tl_web/templates/confirm.html` — `{{ line.qty or "" }}`, unit only with a quantity (fix F1)
- `packages/tl-web/tests/test_web_assignment_confirm.py` — case 1 row checks (F2), case 4 quantity and no-"None" checks (F1); `rows` helper
- `packages/tl-web/tests/walk.py` — two `NO_RECORD_TEXT` rows under `# --- P2-RT1 T2c rows` (first attempt, unchanged)
- `docs/reports/P2-RT1/T2c.md` — this report

## Commands and output
```
$ uv sync --all-packages                        (done, no change to uv.lock)
$ uv run pytest -q packages/tl-web/tests/test_web_assignment_confirm.py
(first run: 1 failed, 14 passed — the rebar name assertion; fixed as deviation 3)
$ uv run pytest -q packages/tl-web/tests/test_web_assignment_confirm.py
15 passed in 45.14s
$ just check       (tail of output)
uv run python -m tl_api.openapi --compat          ok
uv run python dev/tools/check_licences.py
licences ok                                        exit 0
$ just gate packages/tl-web/tests/test_web_assignment_confirm.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py
part 1: exit 0, 112 passed in 379.16s (0:06:19)
gate: no memory cap (systemd-run unavailable)
gate: PASS                                         exit 0
```

## Tests
- `test_the_controller_sees_each_step_line_and_confirms_what_was_seen`: two rows checked for name, traveler key, state, empty quantity, "done by 1", done_at; hidden ids equal the ledger's; posting confirms, HX-Redirect set, both steps confirmed; "None" absent
- `test_an_assignment_not_yet_done_shows_no_form_and_a_forced_post_is_refused`: "not waiting", no form; forced POST refused with `MSG_STATE`, ledger unchanged
- `test_the_doer_and_the_assignee_are_refused`: rob without words (access refusal); rob with both words (assign `MSG_DOER`)
- `test_a_doer_who_holds_both_words_is_refused_as_a_doer`: uma, both words, route `MSG_DOER`
- `test_a_controller_with_only_the_assign_word_is_refused_for_both_words`: `MSG_BOTH_WORDS`
- `test_a_stale_view_is_refused_and_a_fresh_one_confirms`: pour quantity 12 on the page, no "None"; disagreeing fact gives `MSG_FACT_CHANGED`; fresh view confirms
- `test_a_forged_traveler_or_step_is_ignored_and_the_server_reads_its_own`
- `test_a_missing_or_non_number_field_answers_the_fixed_text` (2 cases)
- `test_no_token_or_a_wrong_one_is_refused_as_csrf`
- `test_the_page_carries_no_record_id_and_no_actor_string`
- `test_a_restricted_assignment_answers_as_a_missing_one_to_a_plain_reader` (GET and POST)
- `test_a_controller_and_the_admin_read_the_restricted_confirm_page` (dora, ada)
- `test_an_agent_token_behind_the_cookie_is_refused` (401)

## Learnings (proposed)
- `LineRow.qty` is the planned text (None on step lines); the recorded quantity is `StepRow.quantity`. A page that prints `{{ x }}` on a None renders the word "None"; guard it in the template.
- The S4 walk world names the rebar step "reinforcement" (step key `rebar`). Tests should take display names from the read, not from the step key.
- `check_seen` (route confirm) refuses only a fact that disagrees with a seen one; a corroborating fact never makes a view stale.
- Assign confirm runs route's confirm checks too, so a step doer who is not the assignee gets route's `MSG_DOER`.

## Open questions / Blocked
none
