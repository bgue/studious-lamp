# P2-SCH2-T03 — Read routes: the list of certified schedules and one header

Status: staged r2 (needs T01 merged; the dispatching round re-reads it against the merged code)
Tier: haiku
Kind: ticket
Review: full
Labels: api, confidentiality
Depends on: T01 merged (`certified.py`; the hook `tl_mod_schedule.routes_certified:router` and its stub exist from S2)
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
- Order inside a route: dependency `_view_reader` first (the pattern of `tl_api/routes/punch.py:_view_reader` with the action of
  `tl_mod_qr/routes.py`: `guard("schedule.certified.read")`, an action no agent holds, then `require_word` for `schedule.view` on `project:<project>` through `holder_for_principal`),
  before any read; then `ctx.backend(True)` and one call into `certified.py` with scope `project:<project>`.
- A `limit` over 5000 or a malformed `as_of` is the framework's 422 (query validation), never clamped; a `ValueError`
  from the view is mapped to the same 422 shape the API already uses.
- The not-found of a schedule, a number or another project is the one 404 `schedule_not_found` with the text
  `no such certified schedule`; no key or code is echoed.
- Reads only. No command, no write, no new dependency; `tl_api` is imported as `tl_mod_qr/routes.py` does.
- Regenerate `docs/reference/openapi.json` and `packages/tl-api/tests/expected/route_order.txt` with the repo commands
  (`uv run python -m tl_api.openapi --check` names the command); the compatibility gate must pass (additive). Do not run
  `--baseline`.

## Context (read these, nothing else)
- `packages/tl-modules/schedule/src/tl_mod_schedule/routes_certified.py` (the S2 stub), `certified.py`
- `packages/tl-modules/qr/src/tl_mod_qr/routes.py` lines 1-80 (module-package router, imports)
- `packages/tl-api/src/tl_api/routes/punch.py` lines 1-60 (`_view_reader`, `Reader`)
- `packages/tl-api/tests/test_api_punch.py` lines 1-130 (Harness, readers, sign-in), `test_module_hooks_api.py` lines 1-60
may explore: `packages/tl-api/tests/harness.py`

## Allowed paths
- `packages/tl-modules/schedule/src/tl_mod_schedule/routes_certified.py` (edit)
- `packages/tl-api/tests/test_api_certified.py` (create)
- `packages/tl-api/tests/expected/route_order.txt`, `docs/reference/openapi.json`, `packages/tl-api/tests/test_module_hooks_api.py`,
  `packages/tl-api/tests/test_auth_review.py` only as the two new routes and the new action require (list it in the report)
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
2. The header equals `certified_header`; its two paths answer 200 once T04 is merged (check the strings only here).
3. A person without `schedule.view` gets the 403 `forbidden` on both routes; an agent token gets 403 before any read
   (assert no query ran); another project's reader, an unknown schedule and an unknown number get byte-identical 404 bodies.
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
