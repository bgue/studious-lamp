# P2-TOOLS-PG3 · Postgres re-plans the confidentiality SQL on every read
kind: piece · review: full + security · branch `p2/tools-pg3-plan` · base `p2/tools-pg2-slow` (eca27af2; it carries
PG2's memo). Process: `docs/build-spec/process-v3.md` section 2. Found by PG2 (`docs/reports/P2-TOOLS/PG2.md`).

## Problem
Every confidential read emits a ~12 KB hidden-record statement; Postgres plans it on every execution (15-40 ms
planning, under 1 ms execution). SQLite plans in microseconds. Effects on CI (run 46629702966, p2/tools f709b24b):
- shard tests-confidentiality-3 hits the 42-minute job limit; api and mcp confidentiality walks take 100-140 s per case
  on Postgres;
- tests/query `test_query_properties` [postgres] x2 run past the 300 s per-test limit (8 s on SQLite), then
  PendingRollbackError;
- CF1's same-box perf: rfi_filter / corr_filter 1.1-1.7 s on Postgres at 10000 (products pay this too).

## Build
Measure first (EXPLAIN (ANALYZE, SUMMARY) planning vs execution on the walk reads and the property-test queries).
Options in order of preference, pick the smallest that brings planning near execution, and say why:
(a) let the driver reuse plans: server-side prepared statements for the hidden SQL (psycopg `prepare_threshold`, or
    `prepare=True` on the hot statements) with parameters instead of inlined literals where literals vary per call;
    check the generic-vs-custom plan choice still uses the indexes (`plan_cache_mode`);
(b) shrink the statement Postgres has to plan (shared sub-parts once per statement, fewer OR branches) without
    changing what it returns;
(c) a per-transaction materialised hidden-id set (temp table) for multi-read passes.
Same rows on both adapters and SQLite 3.53/3.54; hidden still looks like missing; no signature change to
hidden_sql/filter_events/hidden_row_ids; no schema change without stopping to ask. Pool/connection settings are an
adapter change: say exactly what changes for a deployment.

## Gate
tests/confidentiality (sqlite + postgres; the walks), tests/query, the api/mcp confidentiality walks, tests/webhooks,
`just sqlite354`, `just check`; before/after seconds for the slowest Postgres walk case and the two property tests;
`just perf-ux` Postgres reads at 10000 (old/new on one seed, as CF1 did). Mutation: sentinel plus 2. Report
`docs/reports/P2-TOOLS/PG3.md` ≤15 lines. Prefix `P2-TOOLS-PG3:`.
