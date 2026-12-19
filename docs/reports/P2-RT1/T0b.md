# Report — P2-RT1-T0b

Branch: `p2/rt1-t0b-web-read-client`   Commit: see `git log -1` on this branch (this file is in the commit that adds it)

## Deviations
1. Trailer: the Co-Authored-By line names this implementer's own model (Sonnet), not the model the ticket's harness text named; the session line is kept.
2. Worktree: the ticket's `Worktree` field says `/home/user/wt/rt1-t0b`; the harness path `/home/user/wt/t0b` was used.
3. Pin moved (ticket rule 12): `MIRRORS` count 63 → 68 in `packages/tl-web/tests/test_web_reads_mirror.py::test_the_mirror_count_is_pinned`. The five new keys are `list_travelers`, `get_traveler`, `list_assignments`, `get_assignment`, `my_work_today`.
4. Type-only imports: `AssignmentDetail`, `AssignmentPage` (from `tl_api.routes.assign`) and `TravelerDetail`, `TravelerPage` (from `tl_api.routes.route`) under `TYPE_CHECKING`. `TravelerRow` and `AssignmentRow` are not imported (not used).
5. Lint fix: the first `just check` failed on two E501 lines in the new helper signature and docstring; reflowed, no behaviour change.

## Changed files
- `packages/tl-web/src/tl_web/reads.py`: imports `assign` and `route` route modules; `MIRRORS` +5 rows; new helper `_call_view(route, reader, word, **params)`; five methods `list_travelers`, `get_traveler`, `list_assignments`, `get_assignment`, `my_work_today`, each passing every parameter to the T0a route function.
- `packages/tl-web/tests/test_web_reads_mirror.py`: count pin 63 → 68; `ABSENT` gains `get_traveler`, `get_assignment`; `cases()` gains five rows; new test `test_my_work_today_with_a_day_equals_the_json_route_for_boss` (`today=2026-12-02`, equal to the JSON route).
- `docs/reports/P2-RT1/T0b.md`: this report.

No route added, no schema, no dependency, no `tl_mod_*` import in `tl_web`.

## Commands and output
```
$ uv sync --all-packages                 exit 0
$ just check                             CHECK EXIT 0 (ends "licences ok")
$ just gate packages/tl-web/tests/test_web_reads_mirror.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_web_confidentiality_walk.py
part 1: exit 0, 113 passed in 280.01s (0:04:40)
gate: PASS
```

## Tests
- The mirror comparison runs the five new reads against the JSON routes for `boss` and `bob`; `bob` received 200 on the list routes (no 403 escalation was needed).
- `get_traveler` and `get_assignment` on the absent keys match the route's 404 `no traveler` / `no assignment`.

## Learnings (proposed)
- `reads.py` already has three near-identical `_call_*` helpers (`_call_viewed`, `_call_requisitions`, `_call_models`); a shared helper taking the reader would remove the copies. Not done here (ticket scope).

## Open questions / Blocked
none
