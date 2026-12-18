# Report — P2-RT1-T0a

Branch: `p2/rt1-t0a-read-routes`   Commit(s): see the commit that adds this file (`git log -1`)

## Deviations
1. Trailer: the Co-Authored-By line names the implementer's own model, not the model the task text named; the session line is kept.
2. Worktree: the ticket's `Worktree` field says `/home/user/wt/rt1-t0a`; the harness path `/home/user/wt/t0a` was used.
3. Consequential pins moved (ticket rule 12), before → after:
   - `packages/tl-api/tests/test_module_hooks_api.py`: `RT1_READ_ROUTES` (5 `GET` lines) added to the `new - old` set and to the length sum.
   - `packages/tl-api/tests/test_auth_review.py`: `AGENT_MAY_NOT` gains `route.view`, `assign.view`.
   - `tests/confidentiality/test_twin_walk.py`: `_FULL["api"]` 1284 → 1289 (the test printed 1289 as ticketed; the number was not set blind); one comment line.
   - `packages/tl-api/tests/test_confidentiality_walk.py`: one `assert {…five paths…} <= paths` block.
   - `docs/reference/openapi.json`: regenerated; 5 paths and 8 schemas added (`TravelerDetail`, `TravelerPage`, `TravelerRow`, `StepRow`, `AssignmentDetail`, `AssignmentPage`, `AssignmentRow`, `LineRow`). A key-level comparison with HEAD shows additions only; `--compat` passes. The text diff is large only because the file is key-sorted and git aligns the inserted blocks.
4. Lint fixes in the new files (ruff E501, `ruff format`) and in `test_module_hooks_api.py` (the length sum split over lines). No behaviour change.
5. The first `just gate` run failed in `test_openapi.py::test_the_committed_document_is_current`: a docstring that became an OpenAPI description was edited after the regeneration. Fixed by shortening the docstring and regenerating; the gate was then re-run and is green (see below).

## Changed files
- `packages/tl-api/src/tl_api/routes/route.py` — `view_reader` (`guard("route.view")` + `require_word`), `GET travelers`, `GET travelers/{key}`; 404 `no traveler`.
- `packages/tl-api/src/tl_api/routes/assign.py` — `view_reader` (`assign.view`), `GET assignments`, `.../{key}`, `GET my-work` (`today` defaults to the server date); 404 `no assignment`.
- `packages/tl-modules/route/src/tl_mod_route/routes.py`, `packages/tl-modules/assign/src/tl_mod_assign/routes.py` — shims re-exporting `router`.
- `packages/tl-modules/route/src/tl_mod_route/module.py`, `packages/tl-modules/assign/src/tl_mod_assign/module.py` — one `read_routers=` line each, after `commands=`.
- `packages/tl-api/tests/test_routes_rt1.py` — new, 29 tests (SQLite).
- The pins listed above, and `docs/reference/openapi.json`.

## Commands and output
```
$ uv sync --all-packages                      (ok)
$ just check                                  CHECK EXIT 0 (ends "licences ok")
$ just gate <the 15 acceptance paths>         part 1: exit 0, 748 passed, 4 xfailed in 1356.63s
                                              gate: PASS   (first run: 1 failed, the openapi staleness above; fixed)
$ uv run python -m tl_api.openapi --check    exit 0
$ uv run pytest packages/tl-api/tests/test_routes_rt1.py -q   29 passed in 73.27s
```

## Tests added
- `packages/tl-api/tests/test_routes_rt1.py`:
  - lists and details as `user` and `controller`: keys sorted, totals, filters (`state`, `subject_key`, `assignee`, `on`);
  - `my-work?today=2026-12-02` lists the open assignment for rob; nothing for dora; nothing on 2026-12-05;
  - 422 for `today=2026-13-45`, bad `on`, bad `state`, `limit` 0 and 501;
  - hidden equals missing for the restricted traveler and assignment as `user` (`MISSING_KEY`, `moved(key)`); the 404 text does not hold the key;
  - `controller` and `admin` read the restricted pair;
  - no token is 401 on all five routes; agent token is 403 on all five;
  - no body given to `user` or `agent` holds a word of the restricted line.

## Learnings (proposed)
- `docs/reference/openapi.json` takes each route's docstring as its `description`, so a multi-line docstring changes the committed file and fails `--check`. Keep route docstrings to one line.
- `just gate <paths>` runs as one part with no ok-key: about 22 minutes for these 15 paths.

## Open questions / Blocked
none
