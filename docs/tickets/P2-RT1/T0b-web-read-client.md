# P2-RT1-T0b — the web read-client mirror of the five read routes

Status: ready after T0a merges (r4 2026-12-17; the orchestrator dispatches it from the merged head, nothing to paste)
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: T0a merged (the routes `tl_api.routes.route` and `tl_api.routes.assign`, their `view_reader` functions and `__all__` row types)
Branch: `p2/rt1-t0b-web-read-client`
Worktree: `/home/user/wt/rt1-t0b`

## Haiku-ability check (`01-tiers.md` section 6), r4
1 four files to read: yes. 2 interfaces in the repo once T0a is merged (the five route functions; pattern `_call_requisitions`): yes. 3 a pin to move and a test to extend (`test_web_reads_mirror.py`): yes. 4 about 110 lines of code and 70 of tests in two files: yes. 5 no Sonnet-table row: yes. 6 no schema, no dependency (types come from `tl_api`, which `tl-web` declares), no interface beyond five client methods: yes. 7 yes.

## Goal
`WebReadClient` (`packages/tl-web/src/tl_web/reads.py`) gets five methods that call the T0a route functions in the request's context after the same checks the route makes, and five `MIRRORS` rows:
```
list_travelers(project, *, state=None, subject_key=None, limit=200) -> TravelerPage        MIRRORS "list_travelers": "list_travelers"
get_traveler(project, key) -> TravelerDetail                                               "get_traveler": "get_traveler"
list_assignments(project, *, state=None, assignee=None, on=None, limit=200) -> AssignmentPage   "list_assignments": "list_assignments"
get_assignment(project, key) -> AssignmentDetail                                           "get_assignment": "get_assignment"
my_work_today(project, *, today=None) -> list[AssignmentDetail]                            "my_work_today": "my_work_today"
```
(`on` and `today` are `datetime.date | None` as the routes take them; pass every parameter to the route function, which is called directly.) A missing or hidden key raises the route's `RecordNotFoundError` as the other `get_*` mirrors do.

## The one new helper (copy `_call_requisitions`, lines 639 to 655 of `reads.py`)
`_call_view(self, route, reader, word, **params)`: in the request's context run `self._ctx.authorizer.authorize(principal, word, self._path)`, `self._ctx.authorize(principal.actor, word, self._path)`, then `actor = reader(params["project"], self._ctx, principal.actor, principal)` and `return route(ctx=self._ctx, actor=actor, **params)`. The routes' `Reader` nests the guard, so `guard_action` cannot see it (that is why requisitions has its own helper); `reader` is the route module's public `view_reader`, `word` its `VIEW_WORD`. Leave `_call_requisitions` alone.

## Traps (each fails a test that is in the gate)
- Import the route modules as `from tl_api.routes import route as route_routes` and `assign as assign_routes`. Import the row types only under `TYPE_CHECKING`, from `tl_api.routes.route` and `tl_api.routes.assign` (their `__all__`). Never import `tl_mod_route` or `tl_mod_assign` anywhere in `tl_web` (`test_declared_dependencies.py::test_no_new_module_import_is_undeclared`; a dependency line is an escalation).
- `test_web_reads_mirror.py`: `len(MIRRORS) == 63` becomes 68; `cases()` gets five rows (`list_travelers`, `list_assignments`, `my_work_today` with `{"project": P}`; `get_traveler` `(P, "P123-TRV-9999")` and `get_assignment` `(P, "P123-ASG-9999")`, params `{"project": P, "key": ...}`; `today` is `None` for `my_work_today`, so pass no query); the two `get_*` names join `ABSENT` (this world holds no traveler: route and mirror both answer 404 `no traveler` / `no assignment`, the test matches `no `). Add one test that `my_work_today(P, today=date(2026, 12, 2))` equals the JSON route with `today=2026-12-02` for `boss`.
- The mirror test's operation ids must exist in `world.app`: they do once T0a is merged (`list_travelers`, `get_traveler`, `list_assignments`, `get_assignment`, `my_work_today`).

## Context (read these, nothing else)
`packages/tl-web/src/tl_web/reads.py` (lines 25 to 140, 637 to 700), `packages/tl-web/tests/test_web_reads_mirror.py` (lines 1 to 100, `cases`, the `ABSENT` branch of the comparison test), `packages/tl-api/src/tl_api/routes/route.py` and `assign.py` (as merged), `docs/reports/P2-RT1/T0a.md`.

## Allowed paths
`packages/tl-web/src/tl_web/reads.py`, `packages/tl-web/tests/test_web_reads_mirror.py`, `docs/reports/P2-RT1/T0b.md`. Pin moved: the mirror count only (list it).

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-web/tests/test_web_reads_mirror.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_web_confidentiality_walk.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T0b: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T0b.md` (deviations first, at most 60 lines).

## Gates and approvals
No new route (the mirror calls routes T0a added). No gate 8 line.

## Escalation triggers
Stop and report *Blocked* if: a T0a route or `view_reader` differs from the above; the `bob` reader is refused (403) on a list route in the mirror comparison; a `tl_mod_*` import or a dependency seems needed; a file outside Allowed paths must change; two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D22 (Q1): web reads go through `WebReadClient`. D26, D27 as in T0a.
