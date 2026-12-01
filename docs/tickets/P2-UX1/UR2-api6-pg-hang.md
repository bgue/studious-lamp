# P2-UX1-UR2 · gate part tl-api-6 hangs on Postgres on p2/ux1 (CI part cap 3600 s, no pytest summary)
kind: piece · review: full · branch `p2/ux1-ur2-hang` · base `p2/ux1` (c07f9d1c). Process: process-v3 section 2.
CI runs 46663547574 (81509fe9) and 46717249180 (c07f9d1c), shard tl-api-6: `exit 124, (part timeout after 3600s) no
pytest summary line`. The same part passes on p2/tools CI (05c3c394, green) and locally on SQLite (832 passed, 12 min).
So a p2/ux1-only change hangs under Postgres (CI sets TL_REQUIRE_POSTGRES=1; parity tests run on postgres too), and the
300 s per-test signal timeout does not end it (a blocked C call, a non-daemon thread, or a lock wait).
Find the test: `bash dev/gate.sh --list-targets` for tl-api-6's files; run them with `--adapters postgres` (TL_PG_URL,
TL_REQUIRE_POSTGRES=1) and `-p no:randomly -v --timeout=120 --timeout-method=thread` through run_heavy, timebox 45 min;
`pg_stat_activity` (read only) for a waiting lock. Fix the cause (likely a UX1 unit: people read, settings writable,
H1 action hooks, forms draft) and make a hang fail fast (thread-method timeout for that file if signal cannot
interrupt it). Gate: the tl-api-6 files on sqlite and postgres, `just check`. Report docs/reports/P2-UX1/UR2.md ≤10
lines. Prefix `P2-UX1-UR2:`.
