# P2-UX2-TW1 · twin-walk readers on Postgres in minutes, same answers
kind: piece · review: full + security · branch `p2/ux2-tw1` · base `p2/ux2`. Process: `docs/build-spec/process-v3.md`.

## Why
`tests/confidentiality/test_twin_walk.py` readers take 7-11 min each on Postgres (DEFERRED row "Postgres runtime of
tests/confidentiality twin_walk readers"): one visibility query per item (`cur_feed_tags`, `cur_core_record` lookups),
re-planned each time. It is the longest CI shard (100-min cap) and blocks the full Postgres run Phase 2 exit needs.
CF1/PG3 staged the chain as MATERIALIZED CTEs; PG2 added `confidentiality.remembered()` (per-pass memo by viewer).
## Build
Profile one reader on Postgres; find where the per-item statements come from (product read path or the walker). Batch
them: ask once per page/channel and viewer (`hidden_among`, the remembered memo, or a set query), same checks in the
same order. If the walker itself is the cost, batch there without changing what each channel is asked. Never cap,
sample or drop readers, channels or items; never widen a viewer; hidden must stay byte-equal to missing.
## Tests
The existing twin walk and hidden-equality tests on both databases are the proof (same answers). Add a test that the
batched path and the single-item path answer identically for a mixed hidden/visible id set, per viewer.
## Gate
`just check`; one reader on Postgres before/after (time it); the walk file on SQLite. Do NOT run the whole walk file
on Postgres yourself (about 40 min): say so in the report and the orchestrator runs it. Mutation: sentinel + 2 (batch
drops the viewer; batch answers visible for an id it did not ask). Report `docs/reports/P2-UX2/TW1.md` ≤15 lines.
Prefix `P2-UX2-TW1:`.
