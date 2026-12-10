# P2-SCH2-T03 — Read routes: the list of certified schedules and one header

Status: dispatched r5 (re-read against merged T01 and T04 `d01dc941`; D16, D20 added)
Tier: haiku
Kind: ticket
Review: full
Labels: api, confidentiality
Depends on: T01 merged (`certified.py`), T04 merged (`routes_certified_tables.py` defines `Ctx`, `Reader`; the `schedule.certified.read` pin is already in `test_auth_review.py`); the hook `tl_mod_schedule.routes_certified:router` and its stub exist from S2
Branch: `p2/sch-t03-routes-list-header`
Worktree: `/home/user/wt/sch/t03` (from `p2/sch`)

## Goal
`routes_certified.py` holds two GET routes on the module's router. Nothing is edited in `tl-api`. Both read through
`certified.py` only.

## Rules
- Routes (all under `/projects/{project}`):
  - `GET /certified-schedules`, `operation_id="list_certified_schedules"`, query `schedule` (max 120), `kind` (max 32),
    `status` (`current|past|all`, default `current`), `as_of` (`YYYY-MM-DD`, pattern-checked), `limit` (1 to 5000, default
    1000), `offset` (0 to 10**9) -> `certified.CertifiedList`.
  - `GET /certified-schedules/{schedule}/{number}`, `operation_id="get_certified_schedule"`, `number` 1 to 10**9 ->
    `certified.CertifiedScheduleView`.
- Entry: import `Ctx`, `Reader`, `Limit`, `Offset` from `tl_mod_schedule.routes_certified_tables` (T04 owns them, merged, public names; `Limit` is
  1 to 5000 and `Offset` 0 to 10**9, 422, never clamped; `Reader` is `guard(READ_ACTION)`, an action no agent holds, then the word
  `schedule.view` on `project:<project>`, before any read). Do not copy the dependency; route functions take `ctx: Ctx, actor: Reader` as T04's do. Then
  `ctx.backend(True)` and one call into `certified.py` with scope `project:<project>`.
- A `limit` over 5000 or an `as_of` that does not match `^\d{4}-\d{2}-\d{2}$` is the framework's 422 (query constraints), never
  clamped. `certified_list` also raises `ValueError` for a pattern-valid impossible day (`2026-02-30`): the route catches it and
  raises `fastapi.exceptions.RequestValidationError([{"type": "value_error", "loc": ("query", "as_of"), "msg": str(exc), "input": as_of}])`,
  which `tl_api/app.py` already renders as the 422.
- The not-found of a schedule, a number or another project is the one 404 `schedule_not_found` with the text
  `no such certified schedule`; no key or code is echoed. D16: the list's `schedule` filter naming an unknown or other-project code
  is that same 404 (`certified_list` raises it), never an empty list; the route lets it through.
- Reads only. No command, no write, no new dependency; `tl_api` is imported as `tl_mod_qr/routes.py` does.
- Regenerate `docs/reference/openapi.json` and `packages/tl-api/tests/expected/route_order.txt` with the repo commands
  (`uv run python -m tl_api.openapi --check` names the command); the compatibility gate must pass (additive). Do not run
  `--baseline`.

## Context (read these, nothing else)
- `packages/tl-modules/schedule/src/tl_mod_schedule/routes_certified.py` (the S2 stub), `certified.py`
- `packages/tl-modules/schedule/src/tl_mod_schedule/routes_certified_tables.py` lines 1-75 and one route (merged T04: `Ctx`, `Reader`, `Limit`, `Offset`, `READ_ACTION`)
- `packages/tl-api/tests/test_api_certified_tables.py` lines 1-135 and `test_unknown_and_other_project_answer_one_404`: copy its `Cast`, `nina`, `world`, `pair`, `get_at` helpers into your own file (tests do not import each other); `nina` is the no-word reader
- `packages/tl-modules/qr/src/tl_mod_qr/routes.py` lines 1-100 (module-package router, imports)
- `packages/tl-api/tests/test_module_hooks_api.py` lines 1-60
may explore: `packages/tl-testkit/src/tl_testkit/api/harness.py`, `packages/tl-modules/schedule/tests/test_certified_views.py` (`three_published`; `world.certify(id, kind, at=...)`)

## Allowed paths
- `packages/tl-modules/schedule/src/tl_mod_schedule/routes_certified.py` (edit)
- `packages/tl-api/tests/test_api_certified.py` (create)
- `packages/tl-api/tests/expected/route_order.txt`, `docs/reference/openapi.json`, `packages/tl-api/tests/test_module_hooks_api.py`,
  `packages/tl-api/tests/test_auth_review.py` only as the two new routes require (the action line is T04's; list any edit in the report)
- `docs/reports/P2-SCH2/T03.md` (create)

## Acceptance
```
uv run ruff format --check packages/tl-modules/schedule packages/tl-api/tests/test_api_certified.py
uv run ruff check packages/tl-modules/schedule packages/tl-api/tests/test_api_certified.py
uv run pyright packages/tl-modules/schedule packages/tl-api/tests/test_api_certified.py
uv run python -m tl_api.openapi --compat
just gate packages/tl-api/tests/test_api_certified.py packages/tl-api/tests/test_module_hooks_api.py
```

## Tests to add (`test_api_certified.py`; world from `ScheduleWorld`, three certifications as in T01)
1. The list: defaults to current; `status`, `schedule`, `kind`, `as_of` as in T01; `limit` 5001 and `as_of=2026-02-30` are 422.
2. The header equals `certified_header`; its two paths (bare project key, no `project:` prefix) answer 200 (T04 is merged).
3. A person without `schedule.view` (`nina`: the test-only `module_roles._derived` patch as in T04; the shipped role table gives everyone the word, D20) gets the 403 `forbidden` on both routes, also for an unknown schedule (never 404), and a spy on `certified_list` and `certified_header` records no call; an agent token gets 403 before any read (same spy); the same request under `/projects/OTHER` as bob (as T04's test does; `ScheduleWorld.certify` always uses `BASE`'s scope), an unknown schedule, an unknown number and the list with `?schedule=NOPE` get byte-identical 404 bodies (D16).
4. Both routes are GET only: POST, PUT, PATCH, DELETE on the paths are 405.
5. The two routes appear in the route-order pin and in OpenAPI with their operation ids; nothing else moved.

## Report requirements
Standard report plus the two regenerated files and why.

## Escalation triggers
- Stop and write *Blocked* if a route needs an edit in `tl-api` source or a new error row.
- Stop if `--compat` reports a non-additive change.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
