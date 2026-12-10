# P2-SCH2-T04 — Read routes: activities and relationships, JSON and CSV

Status: staged r2 (needs T01 merged; the dispatching round re-reads it against the merged code)
Tier: haiku
Kind: ticket
Review: full
Labels: api, confidentiality
Depends on: T01 merged (the hook `tl_mod_schedule.routes_certified_tables:router` and its stub exist from S2); T03 runs in the same wave
Branch: `p2/sch-t04-routes-tables`
Worktree: `/home/user/wt/sch/t04` (from `p2/sch`)

## Goal
`routes_certified_tables.py` holds two GET routes: the activities and the relationships of one certification, as JSON or
CSV, paged so that no page ever cuts rows silently.

## Rules
- Routes under `/projects/{project}`:
  - `GET /certified-schedules/{schedule}/{number}/activities`, `operation_id="list_certified_activities"`
  - `GET /certified-schedules/{schedule}/{number}/relationships`, `operation_id="list_certified_relationships"`
  - query: `format` (`json|csv`, default `json`), `limit` (1 to 5000, default 1000), `offset` (0 to 10**9).
- JSON answers `certified.ActivityTable` or `RelationshipTable` (rows, `total`, `offset`, `limit`, `next_offset`, header).
- CSV answers `certified_csv.csv_text(COLUMNS, rows, TEXT_COLUMNS)` with `Content-Type: text/csv; charset=utf-8`,
  `Content-Disposition: attachment; filename="<schedule>-C<number>-<activities|relationships>-<offset>.csv"` (the schedule
  code reduced to `[A-Za-z0-9._-]`, anything else `_`), `Cache-Control: private`, and the paging facts as headers:
  `X-Total-Count`, `X-Offset`, `X-Row-Count` (rows in this page), `X-Next-Offset` (empty on the last page). The rows equal
  the JSON rows of the same page, column for column.
- Same entry as T03: `_view_reader` (`guard("schedule.certified.read")`, then the word `schedule.view` on the project) before any read;
  one 404 `no such certified schedule`; `limit` over 5000 is 422, never clamped; a page past the end is 200 with no rows and
  the true `total` (not an error).
- Reads only. No dependency. Regenerate `docs/reference/openapi.json` and `route_order.txt` with the repo commands; if T03
  merged first, rebase and regenerate (code 131); `--compat` must pass.

## Context (read these, nothing else)
- `packages/tl-modules/schedule/src/tl_mod_schedule/routes_certified_tables.py` (the S2 stub), `certified.py`, `certified_csv.py`
- `packages/tl-modules/qr/src/tl_mod_qr/routes.py` lines 1-120 (a CSV and JSONL export route, headers)
- `packages/tl-api/src/tl_api/routes/punch.py` lines 1-60 (`_view_reader`)
- `packages/tl-api/tests/test_api_punch.py` lines 1-130 (Harness, readers)
may explore: `packages/tl-api/tests/harness.py`

## Allowed paths
- `packages/tl-modules/schedule/src/tl_mod_schedule/routes_certified_tables.py` (edit)
- `packages/tl-api/tests/test_api_certified_tables.py` (create)
- `packages/tl-api/tests/expected/route_order.txt`, `docs/reference/openapi.json`, `packages/tl-api/tests/test_module_hooks_api.py`,
  `packages/tl-api/tests/test_auth_review.py` only as the two new routes require (list it in the report)
- `docs/reports/P2-SCH2/T04.md` (create)

## Acceptance
```
uv run ruff format --check packages/tl-modules/schedule packages/tl-api/tests/test_api_certified_tables.py
uv run ruff check packages/tl-modules/schedule packages/tl-api/tests/test_api_certified_tables.py
uv run pyright packages/tl-modules/schedule packages/tl-api/tests/test_api_certified_tables.py
uv run python -m tl_api.openapi --compat
just gate packages/tl-api/tests/test_api_certified_tables.py packages/tl-api/tests/test_module_hooks_api.py
```

## Tests to add (`test_api_certified_tables.py`)
1. Walk every JSON page by `next_offset` with `limit=3` over a snapshot of more than 3 activities: each row once, count equals
   `total` and the header's `activity_count`; same for relationships.
2. The CSV page rows equal the JSON page rows; paging headers are right on the first, a middle and the last page
   (`X-Next-Offset` empty on the last); the header row is on every page; a page past the end has the header only and `X-Row-Count: 0`.
3. A name starting with `=` is written `'=...` in CSV and untouched in JSON; a name with a comma, quote and newline round-trips.
4. `limit=5001`, `limit=0`, `offset=-1`, `format=xml` are 422.
5. The twin and entry checks of T03 on these two routes (no word 403, agent 403 before any read, unknown and other-project
   byte-identical 404).
6. A certification's first page is byte-identical before and after a later certification of the same kind (immutability).

## Report requirements
Standard report plus the regenerated files and why.

## Escalation triggers
- Stop and write *Blocked* if a header cannot be set through the framework without an edit in `tl-api` source.
- Stop if `--compat` reports a non-additive change.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
