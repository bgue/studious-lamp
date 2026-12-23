# SP5 tl-core in chunks, weights from the first register run   kind: piece   review: full   base: p2/register

## Measured (run 51376642991, 2026-12-23, 53 min wall, sqlite and Postgres)
`tl-core` hit its 2,910 s cap at 40% (`tests-tools-4`, `tests-property` got no time). It is not a hang:
`test_channels_formfill_stopwins.py` took 22 min 32 s (168 of its cases build a world each, about 7 s on Postgres),
the other `test_channels_formfill_*` files 1 to 4 min each. `tests-confidentiality-2` was cut at 1,140 s, past 80%: `mod-forms`
(334 s in the table) took 700 s, itself 186 s in the table.

## Build
1. `dev/gate.sh` chunk table: split `packages/tl-core/tests` so that no chunk is estimated over 25 min on both adapters. Chunks are by file
   count in name order today: the slow channel files sit together, so check the estimate per chunk from the log's file times and use
   the existing `alone:` form for `test_channels_formfill_stopwins.py` if that is what evens it out. The union of all parts is every file, once.
2. `docs/reports/P2-CI/ci-durations.txt` from run 51376642991 (`dev/ci-durations.sh --logs`; job logs are also in the scratch folder
   named in the dispatch). Cut parts get an estimate: say how. New parts (`mod-techreg`, `tests-kit`) get measured rows.
3. P2-CI-T4b review F2 (DEFERRED row): `test_ci_weights.py` hard-codes `tl-core` as the heavy part; key it on a part that is never
   chunked and drop the row.
4. Shards stay 20. Print the plan before and after: longest shard, spread. Target: longest estimate under 35 min.

## Limits
No test removed, skipped, marked or moved to one adapter: the stop-work cases are a safety rule. No timeout raised to hide a slow part.
Gate: `just check`; `dev/tests`; each new tl-core chunk once with `bash dev/gate.sh --part <name>` on SQLite.
