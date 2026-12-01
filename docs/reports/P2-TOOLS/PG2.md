# P2-TOOLS-PG2 report: webhook catalog test on Postgres

Deviations: `confidentiality.py` is touched (a pass-scoped memo, no schema or index change); not named in the spec.

Cause: `Dispatcher._enqueue` judged each delivery alone. For each of the 1277 deliveries it ran about two dozen
statements over every confidential source (3x `is_hidden`, 3x `hidden_event_streams` = 18 statements,
`hidden_among` for the payload, `get_record_by_id`, `names_hidden_record`). Each such statement is 12 KB of SQL with
about 30 sub-plans; Postgres plans it afresh every time (planning 15 to 40 ms, execution under 1 ms; SQLite plans in
microseconds). So 1277 x ~25 x ~65 ms. cProfile: 114 s of 150 s in `hidden_event_streams` alone. Not a missing index,
not a sequential scan, not N+1 over the data: N+1 over the deliveries, each statement costing planner time.
Measured on 6acf20dc (box, other load present): over 150 s and still running (CI: 1739 s); sqlite 21 s.

Fix (same deliveries, same checks, same order):
- `dispatch.py`: `_judge` asks, once per page of rows and per audience (owner, restricted-only, lowest), which
  records and streams are hidden (and which records the payloads name); `_enqueue` reads those answers.
- `confidentiality.remembered()`: a context manager inside which `is_hidden` and `hidden_among` remember each
  answer by (viewer, id). `run_once` and `_replay` run inside it, so `get_record_by_id`, `_detail` and
  `names_hidden_record` hit the memory. Answers are as of the first question of a pass (a block is one pass,
  never a request).
- An id the prefetch did not ask is answered by the statement as before (the fallback).

After (box, same load, no profiler where noted): [postgres] ~35 s under cProfile (84 s with the first fix only),
dispatch 6.6 s of it; [sqlite] 21 s. Within 2x of SQLite.

Tests: `tests/webhooks/test_confidentiality.py` (two new: `remembered` asks once and answers as the plain
calls; nothing is remembered outside the block), the walks there still pass.

Mutation: sentinel (drop the owner and stream hidden checks in `_enqueue`): killed by
`test_a_plain_user_hears_of_the_internal_item_only`. Targeted: memo hit says visible, killed; stream memo says
never hidden, killed; `is_hidden` memo inverted, killed. Survivors: dropping only the owner `is_hidden` (the stream
check of the owner covers the same record: redundant before the change too); dropping RESTRICTED_ONLY from the
prefetch (answered by the fallback statement: speed only, same result).

Gate (run_heavy pytest, `--adapters sqlite,postgres`; the full `just gate-pg` of these paths ran past 30 min on this
box and was stopped): 316 passed in 2495 s: tests/parity/test_webhooks_parity.py, tests/webhooks, the api and mcp
confidentiality walks, test_integration_confidentiality, the webhook redaction and omit tests. `just check` green.

Shard timeouts (tests-confidentiality-3, tl-api-6 + mod-scaffold + tests-property): the 42-minute step was killed, so
the job logs hold no durations and CI names no slow test. Not the same test, but the same family: on this box the
confidentiality walks of Postgres take 100 to 140 s each (`tl-api test_no_get_route_shows_a_reader...[postgres-*]`
x5, `tl-mcp test_no_read_tool_...[postgres-*]` x2): hundreds of requests, each running the 12 KB hidden-record
statement that Postgres plans afresh. Those are not webhook paths and are not changed here; they stay under the
300 s limit on this box but not by much on a hosted runner. A separate piece (batching or a prepared plan in the
adapter) should take them; `tests/confidentiality/test_twin_walk.py` was not run to completion.
