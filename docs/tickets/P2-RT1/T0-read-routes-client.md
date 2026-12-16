# P2-RT1-T0 — read routes for travelers and assignments, and the web read-client mirror

Status: staged (r3 2026-12-16; decision D22 on Q1; dispatched after S4 and S5 merge; the dispatching round pastes the S4 view signatures and marks this `ready`)
Tier: haiku
Kind: ticket
Review: full
Labels: api, web
Depends on: S4 merged (the views), S5 merged (it edits `route/module.py`; this ticket edits the same file, so it is serial after S5)
Branch: `p2/rt1-t0-read-routes`
Worktree: `/home/user/wt/rt1-t0`

## Haiku-ability check (`01-tiers.md` section 6), r3 pre-check
1 one concern (read routes over existing views, plus their client mirror): yes. 2 interfaces in the repo: open until S4 merges (the views are pasted then). 3 acceptance commands and a test: the mirror pin `packages/tl-web/tests/test_web_reads_mirror.py` and the new route tests: yes. 4 no schema, no word (uses `route.view` and `assign.view`): yes. 5 pattern exists (`routes/punch.py`, `reads.py` methods): yes. 6 no new interface beyond the pasted views: yes once S4 merges. Cost about 0.4 point; one gate 8 line (five GET routes).

## Goal
Five GET routes under `/projects/{project}`: `travelers`, `travelers/{key}`, `assignments`, `assignments/{key}`, `my-work?today=YYYY-MM-DD` (the caller's own assignments; `today` defaults to the server date). Each is a thin call into the S4 view with the request's viewer, after the guard and the module word (`route.view` or `assign.view`), a hidden or missing key answers the one `record_not_found` text, the key not echoed. The two modules name the routers in `read_routers` (`tl_api.routes.route:router`, `tl_api.routes.assign:router`). `WebReadClient` gets five methods that call the route functions through `_call` (`list_travelers`, `get_traveler`, `list_assignments`, `get_assignment`, `my_work_today`). `docs/reference/openapi.json` gains the five paths (additive); the baseline file is not touched. No write route (writes use `run_command` as the forms pages do).

## Interfaces
Pasted at dispatch, verbatim from `docs/reports/P2-RT1/S4.md`: the view functions and row types of `tl_mod_route.views` and `tl_mod_assign.views`. Pattern to copy: `packages/tl-api/src/tl_api/routes/punch.py` (`_view_reader`, `Reader`, `MSG_NOT_FOUND`), `packages/tl-web/src/tl_web/reads.py` (`WebReadClient._call`, `list_rfis`).

## Context (at most 6 files besides AGENTS.md and the ticket)
`routes/punch.py`, `reads.py` (lines 150 to 260), `packages/tl-web/tests/test_web_reads_mirror.py`, `packages/tl-modules/route/src/tl_mod_route/module.py`, the S4 report.

## Allowed paths
`packages/tl-api/src/tl_api/routes/{route.py,assign.py}` (create), `packages/tl-modules/{route,assign}/src/tl_mod_{route,assign}/module.py` (the `read_routers` line only), `packages/tl-web/src/tl_web/reads.py` (five methods), `docs/reference/openapi.json` (regenerated with the repository's command, never by hand), tests (create): `packages/tl-api/tests/test_routes_rt1.py` (list and detail, filters, `my-work` window and order, other project key 404, the word refused with 403, an agent refused by the guard) and the five-reader walk rows for these routes using S4's harness (`tl_mod_assign.walk_world`), `docs/reports/P2-RT1/T0.md`; pins that move because routes and methods exist (list them): `packages/tl-web/tests/test_web_reads_mirror.py`, `tests/services/test_module_hooks.py`, `packages/tl-api/tests/test_module_hooks_api.py`, the twin `_FULL` lists in `tests/confidentiality/twin_channels.py` if they enumerate GET routes (add rows with a reader-by-reader comparison), `packages/tl-api/tests/test_confidentiality_walk.py`.

## Tests to add
As listed under Allowed paths; the hidden-equals-missing comparison for each of the five routes as five readers; the statement count of each route is S4's bound.

## Gates and approvals
Gate 8: the five GET routes are on the `95` line at the merge (OpenAPI additions only; no baseline break).

## Acceptance
```
just check
just gate packages/tl-api/tests/test_routes_rt1.py packages/tl-web/tests/test_web_reads_mirror.py tests/services/test_module_hooks.py packages/tl-api/tests/test_module_hooks_api.py packages/tl-api/tests/test_confidentiality_walk.py
```
Expected: all pass; `just check` clean (openapi `--check` and `--compat`). Commits `P2-RT1-T0: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T0.md` (standard report, deviations first, at most 60 lines).

## Escalation triggers
Stop and report *Blocked* if: a pasted view and the tree disagree; the baseline compat check fails; a route needs a word or a view not named here; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D22 (r3): Q1 answered yes: the web pages read through `WebReadClient`, so this ticket precedes T1 (the twin-walk pin and the viewer in the request context make a direct view call from a page a second read path).
