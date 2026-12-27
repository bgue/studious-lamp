# P2-HSQL L: a record that becomes readable again returns to the lake   kind: piece   review: full

After B. **Why (review F4, proven).** `tl_lake/sync.py` `_visible_again` looks only at the types of confidential sources and their children. A record of any type can now be hidden (no stored row, an absent
module) and be readable later; the lake then lacks it until `tl lake rebuild --yes`. The review's run: 2,713 of 4,577 records, 2,038 of 3,053 links.

1. Drop the limit to those types: what is readable in the ledger for the lowest reader and not in the lake's record table comes back, with its links, property values and events as today. The purge of what is
   hidden is not changed. `_family_types` goes if nothing else uses it.
2. A sync with nothing to bring back must not become slow: measure on the demo ledger and on 100,000 records, before and after.
3. Tests: empty the stored subjects, write once, sync, rebuild the subjects, sync: silver equals a lake built from nothing, table by table. The same with a module absent, then present. Nothing about a hidden
   record is stored at any step. Both databases.
4. Runbook `record-subjects.md`: the line that asks for a lake rebuild goes.

Allowed: `packages/tl-lake/**`, `docs/runbooks/record-subjects.md`, `docs/reports/P2-HSQL/L.md`.
Gates: `just check`; tl-lake; tests/confidentiality tests that name the lake; gate-pg of tl-lake.
