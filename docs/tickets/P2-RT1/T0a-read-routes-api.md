# P2-RT1-T0a — five GET read routes of travelers and assignments

Status: ready (r4 2026-12-17; S4 and S5 merged at `060ec3895`; D22, D26, D27)
Tier: haiku
Kind: ticket
Review: full
Labels: api
Depends on: S4, S5 merged (views; S5 edited `route/module.py`)
Branch: `p2/rt1-t0a-read-routes`
Worktree: `/home/user/wt/rt1-t0a`

## Haiku-ability check (`01-tiers.md` section 6), r4
1 six files to read: yes. 2 interfaces in the repo (S4 views, the punch and requisitions routes): yes. 3 provided pins and a new test file: yes. 4 about 230 lines of code (two near-identical route files of about 110, two 5-line shims) plus about 180 of tests; generated `openapi.json` and one-line pin edits not counted (the web mirror was split out as T0b for this reason): borderline yes. 5 no Sonnet-table row (reads over existing views, no new word): yes. 6 no schema, no dependency (`tl-api` already declares both modules), no interface change: yes. 7 verifiable from the diff and the commands: yes. Cost about 0.3 point; one gate 8 line.

## Goal
Five GET routes, each one call into an S4 view with the request's viewer (`current_viewer()`), after the module word:
`GET /projects/{project}/travelers` (`list_travelers`), `.../travelers/{key}` (`get_traveler`), `.../assignments` (`list_assignments`), `.../assignments/{key}` (`get_assignment`), `.../my-work?today=` (`my_work_today`: the caller's own open assignments; `today` defaults to the server date). A hidden, missing or other-project key answers the one 404 `record_not_found` text (`no traveler` / `no assignment`; the key is not echoed). The word check is the pattern of `routes/requisitions.py` (`guard(VIEW_WORD)` inside a `Reader` dependency, then `require_word`); the guard action is the word itself (`route.view`, `assign.view`), which closes both to agents (D27). No write route.

## Where the code lives (D26; do not deviate)
`route` and `assign` are not in `tl_core.modules.IN_TREE_SURFACES`, so a hook ref may only name `tl_mod_route.*` / `tl_mod_assign.*` (`_check_ref`; naming `tl_api.routes.route` fails module load). So: code in `packages/tl-api/src/tl_api/routes/route.py` and `assign.py` (each `router = APIRouter(tags=[...])`, a public `view_reader(project, ctx, actor, principal) -> str` (T0b calls it), `VIEW_WORD`, `MSG_NOT_FOUND`, and `__all__` re-exporting the view row types the routes return); a shim `packages/tl-modules/route/src/tl_mod_route/routes.py` = `from tl_api.routes.route import router` (assign likewise); in each `module.py` one line `read_routers=("tl_mod_route.routes:router",),` placed directly after the `commands=...` line (T4 adds `cli_groups` after `offline_drafts={}`; keep the two apart so the merge is clean). Do not add a dependency and do not edit `tl_core/modules.py`.

## Interfaces (verbatim from `docs/reports/P2-RT1/S4.md`, rows as `tl_mod_route.views` and `tl_mod_assign.views`)
`traveler_list(conn, scope, *, state=None, subject_key=None, limit=200, viewer=LOWEST) -> TravelerPage`; `traveler_detail(conn, scope, key, *, viewer=LOWEST) -> TravelerDetail | None`; `assignment_list(conn, scope, *, state=None, assignee_id=None, on=None, limit=200, viewer=LOWEST) -> AssignmentPage`; `assignment_detail(conn, scope, key, *, viewer=LOWEST) -> AssignmentDetail | None`; `my_work_today(conn, scope, assignee_id, today, *, viewer=LOWEST) -> list[AssignmentDetail]`. `scope` is `f"project:{project}"`; `MAX_LIMIT` is 500 in both; a bad state or day raises `ValueError`, so type the query parameters so it never gets there: `state` a `Literal` (traveler: `Open`, `In progress`, `Complete`, `Closed`, `Void`; assignment: `Offered`, `Accepted`, `Done`, `Confirmed`, `Cancelled`), `on` and `today` as `datetime.date` (`.isoformat()` to the view), `limit` `Query(ge=1, le=500)`. Query names: travelers `state, subject_key, limit`; assignments `state, assignee, on, limit` (`assignee` goes to `assignee_id`); my-work `today`. Write parameters as `Annotated[..., Query(...)] = default` (T0b calls the functions directly and passes every parameter). `my_work_today` passes the route's `actor` (for example `user:rob`) as `assignee_id`. Use `ctx.backend(True)` and `RecordNotFoundError` as `routes/punch.py` does.

## Context (read these, nothing else)
`packages/tl-api/src/tl_api/routes/requisitions.py` (lines 1 to 70), `routes/punch.py` (the `get_punch_item` body), `packages/tl-modules/route/src/tl_mod_route/module.py` (the `spec()` call), `tests/confidentiality/test_rt1_walk.py` (lines 60 to 140: the `schema_dir`, `db`, `world`, `web` fixtures and the `Web` class: copy them), `packages/tl-modules/assign/README.md` ("The walk harness"), `docs/reports/P2-RT1/S4.md`.

## Allowed paths
`packages/tl-api/src/tl_api/routes/{route.py,assign.py}`, `packages/tl-modules/route/src/tl_mod_route/routes.py`, `packages/tl-modules/assign/src/tl_mod_assign/routes.py` (create); the `read_routers` line of both `module.py`; `docs/reference/openapi.json` (regenerate: `uv run python -m tl_api.openapi`; never edit by hand; `docs/reference/openapi.baseline.json` is not touched, no `just openapi-baseline`); `packages/tl-api/tests/test_routes_rt1.py` (create); `docs/reports/P2-RT1/T0a.md`. Do not edit `tests/confidentiality/test_rt1_walk.py` (parallel tickets add rows; this ticket's walk is its own file, D29).

## Pins this ticket moves (consequential, rule 12; list them in the report)
1. `packages/tl-api/tests/test_module_hooks_api.py`: add `RT1_READ_ROUTES` (the five `GET ...` lines in the form `route_lines` prints, as `SCAFFOLD_ROUTES` is) to the `new - old ==` set and to the length sum.
2. `packages/tl-api/tests/test_auth_review.py`: `AGENT_MAY_NOT` gains `"route.view"` and `"assign.view"` (comment: P2-RT1 T0a, reads closed to agents until RT-2a). Without them `test_every_route_action_is_decided_for_agents` fails.
3. `tests/confidentiality/test_twin_walk.py`: `_FULL["api"]` 1284 to 1289 and one comment line (five routes, one call each: `project` and `key` take one candidate each, no query name triggers a variant). If the test prints another number, stop and report it (Blocked), do not set it.
4. `packages/tl-api/tests/test_confidentiality_walk.py`: one `assert {...five paths...} <= paths` block like the punch one (comment: walked in `test_routes_rt1.py`).
5. `docs/reference/openapi.json` regenerated.
Not expected to move, in the gate to prove it: `test_openapi.py`, `test_openapi_baseline.py`, `test_error_table.py` (no new error type; `not found` is `record_not_found`), `test_agent_scope_walk.py`, `tests/services/test_module_hooks.py`, `tests/services/test_module_conformance.py`, `tests/tools/test_registry_by_hooks.py` (a hook ref must not also be registered by hand in `app.py`).

## Tests to add (`packages/tl-api/tests/test_routes_rt1.py`, SQLite; parity not needed)
List and detail for the readers `user` and `controller` on the `WalkWorld` (keys in order, `total`, a filter each: `state`, `subject_key`, assignment `assignee` and `on`); `my-work?today=2026-12-02` lists the open assignment for `user` (rob) and nothing for `controller`; `today=2026-12-05` lists none; `today=2026-13-45` is the 422; the hidden-equals-missing walk (`assert_hidden_equals_missing`, S4 harness) for the detail of the restricted traveler and assignment as `user` (hidden key swapped for `MISSING_KEY` / `moved(key)`), the list `total` equals the rows listed, and the 404 text does not hold the key; `controller` and `admin` read the restricted pair; no token is 401; an agent token is 403 on all five routes; no response a reader outside `MAY_READ_SECRET` gets holds a word of `hidden_things` (copy that small helper).

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-api/tests/test_routes_rt1.py packages/tl-api/tests/test_module_hooks_api.py packages/tl-api/tests/test_auth_review.py packages/tl-api/tests/test_agent_scope_walk.py packages/tl-api/tests/test_confidentiality_walk.py packages/tl-api/tests/test_openapi.py packages/tl-api/tests/test_openapi_baseline.py packages/tl-api/tests/test_error_table.py tests/confidentiality/test_twin_walk.py tests/services/test_module_hooks.py tests/services/test_module_conformance.py tests/tools/test_registry_by_hooks.py packages/tl-modules/route/tests packages/tl-modules/assign/tests
```
Expected: all pass; `just check` clean (openapi `--check` and `--compat`: additions only). `just check` takes over two minutes: run it in the background. Commits `P2-RT1-T0a: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T0a.md` (deviations first, at most 60 lines, the pins listed with before and after).

## Gates and approvals
Gate 8: the five GET routes are on the `95` line at the merge (OpenAPI additions only; no baseline break).

## Escalation triggers
Stop and report *Blocked* if: a view differs from the signature above; module load fails on a hook ref; the twin walk number is not 1289; the baseline compat check fails; a route needs a word or a dependency not named here; a file outside Allowed paths must change (a consequential pin is the one exception); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D22 (Q1): the web reads through `WebReadClient`, so the routes come first. D26: the code lives in `tl_api`, the hook ref in the module package. D27: reads closed to agents.
