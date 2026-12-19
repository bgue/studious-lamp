# Report — P2-RT1-T2b

Branch: `p2/rt1-t2b-web-offer-accept-done`   Commit: the final commit on the branch (`git log -1`); the code change and this report are one commit

## Deviations
(1) The offer page follows orchestrator decision D39, not the ticket's Acceptance text: the page lists every ready step with no inspection (the `assignment_key is None` filter is removed in `offer_page`), and test 3 expects `formwork`, `rebar`, `embeds` on `w.open_traveler`. The duplicate is refused on POST by the command (`MSG_STEP_ON_ASSIGNMENT`), asserted in test 3.
(2) The commit trailer names Claude Haiku 5.5, the model I run as. The workflow text asked for "Sonnet 5.5"; I did not use that name because it is not my model.
(3) The branch already held my earlier commit `951323ac3` and the merge of `p2/rt1` (`a77728610`). This work is one new commit on top; the earlier blocked state is resolved by D39.

## Changed files
- `packages/tl-web/src/tl_web/pages/assignment_acts.py` — one line: the `assignment_key` filter removed from the offer page's step list
- `packages/tl-web/tests/test_web_assignment_acts.py` — test 3 now expects all three steps on the open traveler and asserts the command's refusal for `formwork`
- `docs/reports/P2-RT1/T2b.md` — this report

Unchanged from the earlier commit: `pages/assignment_acts.py` (four routes), `templates/offer.html`, `tests/walk.py` (four `NO_RECORD_TEXT` rows under `# --- P2-RT1 T2b rows`).

## Commands and output
```
$ uv sync --all-packages
Resolved 191 packages in 6ms
Checked 185 packages in 2ms
$ just check
... ruff, format, pyright, codegen drift, openapi --check/--compat
licences ok
exit=0
$ just gate packages/tl-web/tests/test_web_assignment_acts.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py
part 1: exit 0, 104 passed in 353.64s (0:05:53)
gate: PASS
```
Full gate log is outside the repository (`/home/user/scratchpad-t2b-gate.log`).

## Tests
- `test_web_assignment_acts.py`: 7 tests, all pass on SQLite. Test 3 now expects the three ready steps; the refusal of `formwork` (already on an open line) is asserted there.
- The six gate files: 104 passed in total.

## Learnings (proposed)
- `TravelerDetail.steps[*].assignment_key` is filled only from `cur_route_traveler_step.assignment_id`. `OfferAssignment` does not write that column, so a step already on an open offer reads with `assignment_key=None`. This is the gap D39 records; a read-side filter cannot see it, and the command is the only guard.

## Open questions / Blocked
None. The gap in D39 remains open at the orchestrator level (the DEFERRED row); it does not block this ticket.
