# P2-HSQL B: the hidden statement reads the stored subject   kind: piece   review: full + security

**Goal.** `hidden_sql` follows `cur_core_subject` twice in place of 22 tables twice. Same answers for every record and reader. A record on the way that has no stored row hides the record
from **everyone**, administrators and named persons too (the `system` viewer reads everything, as today).

## Build
1. `confidentiality.py`: `_chain_sql` and `_staged_chain_sql` as in the prototype: the constraint row, then `_HOPS` lookups by primary key; `lost` is the id read by the last lookup,
   NULL when a row is missing at any hop, and its part comes first in the `WHERE`. `_HOPS` stays 2; a constraint is still followed before the hops. `_hop_alias` and its base-36 names go if nothing
   needs them; the reserved prefix `_c` stays. `ALSO_SUBJECT_LINKS`, the class sources, the draft rule and the own-class rule are not changed.
   A viewer for whom there are no parts today (no confidential source installed) must still be refused a record without a row.
2. Module text and ADR-0016: how the subject is followed, and "no row: hidden from everyone". ADR-0041: status "option C built", the measured size.
3. Test data: about ten files or helpers write a record without its module's event, or its module's row by hand (spike, section 6). Each gets the real command or event. Where a test means to
   write by hand (a random world), one helper in `tl_testkit` fills the stored subject from the declared columns. That helper may be called by one line in `tl_testkit/models/world.py`; no
   file under `packages/tl-modules/models` is edited. List every changed test and why in the report.
4. `dev/tools/hidden_sql_headroom.py` and `just pins` keep working: they measure the new statement.

## Tests
- **Equality.** The old builder that the tests keep as the oracle against the new statement: whole-ledger and per-row form, every reader class, on the full demo ledger, the equality world, and
  3,000 random records in random chains with constraints, travelers, second subjects, drafts, NULL and dangling subjects. 0 differences, both databases.
- **No row.** For each reader: a record without its row; its subject without one; the subject's subject without one. Hidden in the statement, in `is_hidden`, `hidden_among`, `visible_rows`,
  events, feed, files and links. A write that names it answers "no record".
- **Stale.** The check of piece T finds a stored subject that differs. A draft's subject changed to a restricted record hides the draft from others in the same transaction.
- **Size.** Ten fake kinds with a subject add 0 bytes. The largest statement is under 7,000 bytes; `test_the_alias_saving_keeps_headroom` is green with its number as it is.
- Speed: `tests/perf/test_budget.py` unchanged and green. Time a one-record read, a page of 1,000 and the whole ledger on both databases before and after, and once with
  Postgres `jit` off (`docs/reports/P2-TOOLS/PG5.md` asks for it).
- Mutants, eight: `lost` dropped; `lost` after an `AND` with a source; one hop; the constraint not followed; the second hop reading the first id; `NOT IN` over a NULL; the draft part dropped;
  the per-row form joined without its key.

## Allowed paths
`packages/tl-core/src/tl_core/{confidentiality.py,subject_chain.py}` (its text); tests and test helpers named in 3 (`packages/*/tests/**`, `packages/tl-modules/*/tests/**` without `models`,
`tests/**`, `packages/tl-testkit/src/**`); `dev/tools/hidden_sql_headroom.py`; ADR-0016, ADR-0041; `docs/reports/P2-HSQL/B.md` (60 lines at most).
## Gates
`just check`; `just gate` of every module's tests, tl-core, tl-api, tl-mcp, tl-web, tests/confidentiality, tests/kit, tests/services, tests/perf, tests/reports, tests/query;
`just gate-pg` of tests/confidentiality, tests/kit, tests/services, quality, permits, forms, route, scaffold. The orchestrator says which run on the box and which on the hosted run.
