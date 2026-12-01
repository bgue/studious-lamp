# P2-TOOLS-PG2 · the webhook catalog test takes 1739 s on Postgres (22 s on SQLite); two shards time out
kind: piece · review: full + security (webhook delivery and confidentiality paths) · branch `p2/tools-pg2-slow` ·
base `p2/tools` (50494f11). Process: `docs/build-spec/process-v3.md` section 2.

## Problem
`tests/parity/test_webhooks_parity.py::test_every_catalog_event_type_is_delivered_and_valid[postgres]` took 1739.51 s
on CI run 46592322527 (shard-39) and over 20 min alone on the box; [sqlite] 22 s. With T3's 300 s per-test limit it now
fails. Suspects: D44 `never_delivered` / `hidden_event_ids` per event or per delivery (`webhooks/dispatch.py`,
`confidentiality.py`), an N+1 or a sequential scan on Postgres, or a missing index. CF1 (now merged) changed the
filter shape: measure on 50494f11 first.
Also: shards tests-confidentiality-3 and tl-api-6 hit the 42-minute job timeout on that run. Find the slow tests
(`--durations` in the job logs) and say whether they are the same cause.

## Build
Find the cause with EXPLAIN ANALYZE / timing; fix it so the test runs within 2x its SQLite time on Postgres. What is
delivered must not change (hidden still never delivered; D44). No index or schema change without stopping to ask
(a migration-free index in a projector's DDL is still a schema change).

## Gate
The webhook parity file and tests/webhooks on sqlite and postgres, the confidentiality walks that touch webhooks,
`just check`. Mutation: sentinel plus 1 (drop the hidden check: a walk must fail). Report `docs/reports/P2-TOOLS/PG2.md`
≤15 lines with before/after seconds. Prefix `P2-TOOLS-PG2:`.
