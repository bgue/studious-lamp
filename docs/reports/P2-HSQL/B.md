# P2-HSQL-B: the hidden statement reads the stored subject

## Deviations
1. **The end of a two-hop chain, and a constraint's own row, are not looked up** (the Build section as written: two lookups). A record
   without its row is hidden, so is a record whose subject has none, and a constraint whose subject's subject has none. For an ordinary
   record the third record on the way is not read: it is judged by that record's class. Nothing is read from either row. Open question 1.
2. `test_subject_declarations.py` (D, not on B0's list) compared the statement's joins with the declarations' list. Replaced by
   `test_the_projector_copies_exactly_the_listed_links` and `test_the_statement_looks_up_the_stored_subject_and_no_declared_table`.
3. Other tests of the old text: `test_hop_aliases_are_unique_and_reserved` is now `test_hop_aliases_are_reserved_and_one_for_each_hop`
   (the other alias tests keep their names); nesting reads one `WITH` table; `test_core` flatness counts 120 `OR` (was 119);
   `test_with_no_confidential_module_nothing_is_hidden` is now `..._only_a_record_without_its_row_is_hidden`.
4. Kit suite planting: `without_subject_row` also takes the type out of the projector's links. The four cases and their assertions are
   unchanged and fail as they should. `_HOPS = 0` still plants a short chain (`lost` is then `hr.id`).
5. `hidden_sql` is `None` only for `system`: callers' "nothing is hidden" shortcuts no longer apply when no module is installed.

## Built
- `confidentiality.py`: `_chain_sql` follows `cur_core_subject` `_HOPS` times; `_row_missing` is the first part of the `WHERE`
  (`rid IS NOT NULL AND lost IS NULL`). `_hop_alias` and `_staged_chain_sql` are gone. `ALSO_SUBJECT_LINKS`, classes, drafts unchanged.
- `subject_chain.py` docstring; ADR-0016 note; ADR-0041 status. Existing databases need one full rebuild.
- Tests: `test_stored_subject_rule.py` (no row on every path and reader, absent module, drift, changed subject in one transaction),
  `test_hidden_sql_equal_random.py` (3,000 records), ten fake kinds add 0 bytes and under 7,000 (`test_hidden_sql_size.py`), old
  against new on the demo (`tests/property/test_record_subject_demo.py`).

## Equality
Old against new, both forms, every reader: equality world, 3,000 random records, demo ledger: 0 differences on both databases, apart
from the allowed one (absent module's type) and the second subjects, which the old builder never read (computed in the tests).

## Size and speed (demo ledger, 4,615 records, median of 7, ms; before to after; user with account, level 1)
| | one record | page of 1,000 | whole ledger |
|---|---|---|---|
| SQLite | 0.33 to 0.13 | 45.8 to 2.5 | 31.8 to 7.9 |
| Postgres | 14.7 to 3.6 | 247 to 9.9 | 56.3 to 12.3 |
| Postgres, `jit` off | 13.5 to 3.6 | 63.7 to 10.2 | 56.7 to 12.2 |

Per-row statement 18,783 to 5,825 bytes; `just pins`: `hidden-sql headroom: 13764 bytes (cap 20000, largest statement 6236)`.

## Mutants (190 targeted tests, SQLite)
Sentinel (`hidden_sql` answers None): 178 failed. All nine killed: `lost` dropped 36; `rid IS NOT NULL` dropped 117; ANDed with a source
29; one hop 17; constraint not followed 165; second hop reads the first id 110; NOT IN over NULL 3; draft part 110; per-row without key 130.

## Gates
`just check`: rc 0 on the final tree. `just pins`: `252 passed`. `just sqlite354`: **not run** (uv 0.11.32 has no CPython 3.12.16; needs >= 0.13).
SQLite: tl-core `4804 passed, 10 skipped`; services, query, perf, reports, integration, property `1720 passed`; kit `321`; techreg `520`; tl-api
`2563`; tl-mcp `777 passed, 1 skipped`; tl-cli, tl-lake, tl-adapters `2415`; dev/tests `474`. Confidentiality: `10 failed` on the first commit
(deviation 2); after the fix both adapters pass in the Postgres run below.
All module dirs in one session: `182 failed, 5870 passed, 2 skipped, 6 errors`. 186 cases are the models list: the 99 names equal B0's
exactly. 2 are schedule certification tests that fail only after `awp/tests/test_cwp.py:390` leaves `SCHEDULE_BASE["actor"]` changed
(they pass in their own directory; test file not edited).
Postgres (`gate-pg`, all PASS): confidentiality halves `626 passed, 3 skipped` and `774 passed, 8 xfailed`; kit `474 passed`;
services, quality, permits, forms, route, scaffold, demo equality `4531 passed, 1 skipped`. tl-web and tl-tui: the orchestrator's.

## Open questions
1. Should the record that ends the chain (and a constraint itself) also need a row? One more lookup, about 90 bytes. No product path
   leaves such a record without one except an absent module's type.
