# P2-SCH2-T07 — Walking test: five readers over the certified schedule routes

Status: staged r6 (T03 T04 merged; re-read r6 against merged code; dispatch r7 with T09; notes r5 r6)
Tier: haiku
Kind: ticket
Review: full
Labels: api, confidentiality, tests
Depends on: T03, T04, T05 merged
Branch: `p2/sch-t07-walk-readers`
Worktree: `/home/user/wt/sch/t07` (from `p2/sch`)

## Goal
AGENTS.md: a new route that can carry record text needs a walking test as five kinds of reader. One test file walks every
certified-schedule route as each reader and proves that what a reader may not read looks exactly like what does not exist.

## Rules
- Readers: (1) signed in, holds no `schedule.view` on the project; (2) holds `schedule.view` on this project; (3) holds
  `schedule.view` on another project only; (4) company admin (an admin is not clearance: reads as a plain person here);
  (5) an agent token. Anonymous gets 401 on every route as everywhere.
- Routes walked: the list, the header, activities and relationships, each as JSON and the two tables as CSV (six calls per
  reader), plus a page past the end and a bad `limit`.
- Required results: reader 2 reads; reader 1 gets the 403 `forbidden` with one body for every route; reader 3 gets exactly the
  answers reader 1 gets (the word is per project); reader 4 as reader 1 unless granted; reader 5 gets the closed guard's 403
  before any lookup (a statement counter or a monkeypatched view that raises must show zero reads).
- Twin world, for reader 2: an unknown schedule, an unknown number, a number of another project's schedule with the same code,
  and a Void or never-certified snapshot's number answer with one status and byte-identical bodies (the not-found text echoes
  nothing); `total` in a list never counts another project's certifications; a certification made in another project after
  the first read leaves the first project's list unchanged.
- Nothing walked may write: after the walk the ledger's last event sequence equals its value before.

## Context (read these, nothing else)
- `packages/tl-api/tests/test_api_certified.py`, `test_api_certified_tables.py` (the T03 and T04 harness use)
- `packages/tl-api/tests/test_confidentiality_walk.py` lines 1-120 (the five-reader pattern, how agents and admins are made)
- `packages/tl-modules/schedule/src/tl_mod_schedule/testing.py` (`ScheduleWorld`)
may explore: `packages/tl-api/tests/harness.py`

## Allowed paths
- `packages/tl-api/tests/test_certified_walk.py` (create)
- `packages/tl-mcp/tests/test_certified_agent_closed.py` (create; the MCP half of reader 5, see r6 notes)
- `docs/reports/P2-SCH2/T07.md` (create)
No production file is edited. A failing walk is a finding: write *Blocked* with the route and the reader.

## Acceptance
```
uv run ruff format --check packages/tl-api/tests/test_certified_walk.py
uv run ruff check packages/tl-api/tests/test_certified_walk.py
uv run pyright packages/tl-api/tests/test_certified_walk.py packages/tl-mcp/tests/test_certified_agent_closed.py
just gate packages/tl-api/tests/test_certified_walk.py packages/tl-mcp/tests/test_certified_agent_closed.py
```

## Tests to add
The walk above, as one parametrised test over (reader, route) plus the twin-world, no-write and cross-project tests.

## Report requirements
Standard report with the reader-by-route table of statuses (at most 12 lines).

## Escalation triggers
- Stop and write *Blocked* on any difference between a hidden and a missing answer; do not weaken a test to get green.

## Staged r5 notes (D20, from merged T04; the dispatch round re-reads again)
- The shipped table derives `schedule.view` from account role `user` and `document_controller`, not per project, so reader 3
  (the word on another project only) cannot be built: use reader 2 asking under `/projects/OTHER`, which must equal the unknown
  schedule 404 (the twin). A reader with no word: first check what an admin-only account gets (`derive` has no `admin` row);
  if it is the 403, it is readers 1 and 4; else use T04's `nina` fixture (test-only patch of `module_roles._derived`).
- Public names to reuse: `READ_ACTION`, `Reader`, `Ctx` in `routes_certified_tables.py`. `TypedRowsMissingError` is 409
  `typed_rows_missing`, not a hidden case. Copy the harness helpers from `test_api_certified_tables.py` lines 1-135.

## Staged r6 notes (D23, T03 T05 merged)
- Reader 5 is refused, never opened (owner default Q9: agent tokens stay closed to certified schedules). Routes: the 403 before any
  lookup on all six calls (T03 and T04 tests already do it per route; the walk repeats it in its table). MCP: new file
  `test_certified_agent_closed.py` (read `packages/tl-mcp/src/tl_mcp/identity.py` lines 36-45, 105-125, 146-185 and
  `packages/tl-mcp/tests/test_certified_mcp.py`): with the REAL authorizer (`identity.token_authorizer`, `MCP_ACTIONS` + `AGENT_ACTIONS`,
  not the open harness default) an agent calling each of the four tools gets `not allowed` and no read runs (monkeypatch the four
  `certified.*` reads to raise); `CERTIFIED_MCP_ACTIONS.isdisjoint(MCP_ACTIONS)`; the four names are in the registered tool list.
  A failing disjointness test is the signal that someone opened the tools: its message says "owner decision Q9, see P2-SCH2 STATE".
- Test helpers to copy (merged): `packages/tl-api/tests/test_api_certified.py` lines 35-130 (`Cast`, `nina`, `world`, `three_published`,
  `certify_three`, `get_at`, `read`) and `test_api_certified_tables.py` lines 45-135. Both files name the project `/projects/P123` and
  the other `/projects/OTHER`.
- Unknown-schedule list filter is 404 `schedule_not_found` (D16), same text as header 404; `TypedRowsMissingError` 409 is not a hidden case.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
