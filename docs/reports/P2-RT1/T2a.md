# Report — P2-RT1-T2a

Branch: `p2/rt1-t2a-web-my-work`   Commit(s): see the commit adding this file (`git log -1`)

## Deviations
1. `walk.py`: the ticket says `my-work` needs no walk row. The gate test `test_every_parameter_route_is_walked_or_named` says otherwise (the route has the `{project}` path parameter), so I added one `NO_RECORD_TEXT` entry for `("GET", "/web/p/{project}/my-work")` under the T2a line. Nothing else in the file changed.
2. `pages/assignments.py`: `LineRow` is not exported by `tl_api.routes.assign` (it lives in `tl_mod_assign.views`, and `tl_web` must not import `tl_mod_*`). The line helper is typed `Any`; no interface changed.
3. Test world: `project_people` lists only grant holders of the project (plus the caller). In the walk world `uma` holds no grant, so the offerer shows as "someone". The test grants `uma` a `quality` viewer role on P123 to check that a named offerer shows by display name.
4. Commit trailer: `Co-Authored-By` names Claude Haiku 5.5 (my own model), not Sonnet as the task text said.
5. Worktree: `/home/user/wt/t2a` as assigned (the ticket's `Worktree` field said `/home/user/wt/rt1-t2a`).

## Changed files
- `packages/tl-web/src/tl_web/pages/assignments.py` — `GET /p/{project}/my-work` (`today` query, server date when absent or not a date) and `GET /p/{project}/assignments/{key}`; `PROJECT_ID` check, `not_found_page` for a bad project.
- `packages/tl-web/src/tl_web/templates/my_work.html`, `assignment.html` — the blocks, history list, `#log-status`, empty note.
- `packages/tl-web/src/tl_web/templates/assignment_acts.html` — Accept and Mark done forms (`hx-post`, hidden `csrf`) for the assignee; Confirm link once Done.
- `packages/tl-web/tests/test_web_assignment.py` — 15 tests (new).
- `packages/tl-web/tests/walk.py` — two `NO_RECORD_TEXT` entries (deviation 1).

## Commands and output
```
$ uv sync --all-packages                     (ok; UV_NATIVE_TLS warning only)
$ just check                                 All checks passed! / 0 errors / licences ok (exit 0)
$ just gate <7 acceptance paths>             part 1: exit 0, 125 passed in 350.70s
                                             gate: PASS
$ uv run pytest packages/tl-web/tests/test_web_assignment.py -q    15 passed in 40.58s
$ uv run pytest packages/tl-web/tests/test_web_confidentiality_walk.py -q    37 passed in 199.44s
```
(The first `just check` failed on ruff format in the new test file, and pyright on `LineRow`; both fixed and re-run green. The first gate failed only on the missing `my-work` walk row; fixed and re-run green.)

## Tests added
- `test_web_assignment.py::test_rob_sees_the_open_assignment_with_its_lines_and_an_accept_form` — my-work lists the open assignment, key link, step names, Offered, Accept form with csrf.
- `::test_rob_sees_nothing_on_a_day_outside_the_window_or_a_bad_day[2026-12-05|nonsense]` — empty note.
- `::test_dora_sees_nothing_offered_to_her_for_the_same_day` — empty note for dora.
- `::test_rob_sees_the_lines_with_step_states_and_the_accept_form` / `::test_dora_sees_the_same_lines_and_no_act_of_the_assignee`.
- `::test_the_acts_follow_the_state_from_accept_to_confirm` — Accept, then Mark done, then Confirm link for dora.
- `::test_people_are_named_by_display_name_never_by_actor` — no `user:rob`/`user:uma`; "someone" for rob, "Uma" for ada.
- `::test_no_record_id_is_printed_on_either_page` — assignment and traveler ids absent.
- `::test_rob_gets_one_404_for_the_restricted_and_the_never_made_assignment` — `assert_hidden_equals_missing`.
- `::test_no_word_of_the_restricted_line_reaches_rob` — no SECRET_WORD, ids or keys.
- `::test_the_readers_of_the_restricted_line_read_its_assignment[dora|ada]`.
- `::test_an_agent_token_behind_the_cookie_is_401`, `::test_no_cookie_is_the_sign_in_redirect`.

## Learnings (proposed)
- Any route with a `{project}` path parameter needs a `walk.py` row, even when it lists only the caller's own rows.
- `project_people` names only grant holders on the project; a test that needs a named offerer must grant that person a project role.

## Open questions / Blocked
none
