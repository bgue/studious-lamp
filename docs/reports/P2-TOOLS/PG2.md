# P2-TOOLS-PG2 report: webhook catalog test on Postgres
Deviation: also edits `confidentiality.py` (pass-scoped memo); no schema or index change.
Cause: `Dispatcher._enqueue` ran ~25 hidden-record statements per delivery (1277 deliveries). Each is 12 KB of SQL
that Postgres re-plans every time (15-40 ms plan, <1 ms run); SQLite plans in microseconds. Not an index or a seq scan.
Fix: `_judge` asks once per page and audience (owner, restricted-only, lowest); `confidentiality.remembered()` makes
`is_hidden`/`hidden_among` remember answers (by viewer and id) for one pass; `run_once` and `_replay` run inside it.
Same checks, same order, same deliveries; an unasked id falls back to the old statement.
Before: CI 1739 s [postgres]; box over 150 s unfinished; [sqlite] 21 s (loaded box).
After, unprofiled, one run (box): [postgres] 24.3 s, [sqlite] 5.8 s: about 4.2x, NOT yet within 2x. cProfile run: pg 35 s.
Left: per-delivery render (links, get_record_by_id) and the hidden_event_streams batch; next step is a further batch.
Gate: pytest via run_heavy, sqlite+postgres, 316 passed (parity, tests/webhooks, api/mcp walks, redaction); `just check` green.
Mutation: sentinel (drop owner and stream checks in _enqueue) killed; memo-hit-visible, stream-memo, inverted memo killed;
id-only memo key killed by `test_the_memory_of_remembered_is_per_viewer` (both orders). Survivors, equivalent: owner
is_hidden alone (stream check covers it); RESTRICTED_ONLY out of the prefetch (fallback, speed only).
Shard timeouts: logs hold no durations (step killed at 42 min). Same family, other tests: api/mcp confidentiality walks
on Postgres take 100-140 s each here (7 cases), same re-planned SQL per request; not webhook paths, not changed.
