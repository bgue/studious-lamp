# P2-HSQL S: nothing serves readers on stale stored subjects   kind: piece   review: full

After B. **Why (review F2, F6).** After an upgrade nothing tells the operator that the table must be rebuilt. An empty table shows an empty system; a link that a release added is not followed until the
rebuild, so records that should be hidden are readable.

**Goal.** A process that serves readers does not start while the table and the modules' columns differ.

1. One function beside `check_demo_account` in `tl_api/startup.py`: run `subject_drift` on one read transaction; any difference refuses to start. The message gives the count, no record id or title, and the
   command (`--only core_subject`, or the full rebuild when a row says so). A missing table: `tl init`, then the full rebuild. `records_left_out` > 0 is a logged warning with the count, not a refusal.
2. Called where the API and web server start, where the MCP server starts, and at the start of `tl lake sync`, `tl lake rebuild` (before anything is wiped) and of the webhook dispatcher's process. Commands an operator repairs with (`init`, `projections`,
   `ledger`, `admin`) are never refused. A new, empty ledger starts.
3. Not at each request, and not inside a transaction that writes. Measure on the demo ledger and on 100,000 records, both databases; over 2 seconds is a stop condition.
4. Tests: each entry refuses for an empty table, for one stale row, for a type that gained a link; each starts after the rebuild; the message holds no id. Mutants: the call dropped at each entry.
5. Runbook `record-subjects.md`: the refusal and what to do.

Allowed: `packages/tl-api/src/tl_api/{startup,main}.py`, the MCP, lake sync and dispatcher entry points, their tests, the runbook, `docs/reports/P2-HSQL/S.md`. Not the viewers, not `packages/tl-modules/models/**`.
Gates: `just check`; tl-api, tl-mcp, tl-lake, tl-cli, tl-web; gate-pg of the new tests.
