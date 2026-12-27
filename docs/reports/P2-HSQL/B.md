# P2-HSQL-B: the hidden statement reads the stored subject

## Deviations
1. Fix round 1 took back the first build's gap: the end of a chain needs a row too (one more lookup, `_HOPS` stays 2). Only a
   constraint's own `cur_core_subject` row is outside the statement. A constraint with no `cur_core_constraint` row is hidden from
   everyone and named by the check. The two DEFERRED rows about `_hop_alias` went whole, the second with its note on the `c0a` test.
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
  (`rid IS NOT NULL AND lost IS NULL`), then the constraint part. `_hop_alias` and `_staged_chain_sql` are gone. `ALSO_SUBJECT_LINKS`, classes, drafts unchanged.
- `subject_drift` names a constraint without its row. Runbook (stop workers, `init`, full rebuild, lake rebuild), DEFERRED,
  `subject_chain.py` docstring, ADR-0016 note, ADR-0041 status. Existing databases need one full rebuild.
- Tests: `test_stored_subject_rule.py` (no row on every path and reader, absent module, drift, changed subject in one transaction),
  `test_hidden_sql_equal_random.py` (3,000 records, with self and circular subjects and constraints about constraints), ten fake kinds add 0 bytes and under 7,000 (`test_hidden_sql_size.py`), old
  against new on the demo (`tests/property/test_record_subject_demo.py`).

## Equality
Old against new, both forms, every reader: equality world, 3,000 random records, demo ledger: 0 differences on both databases, apart
from the allowed one (absent module's type) and the second subjects, which the old builder never read (computed in the tests).

## Size and speed (demo ledger, 4,615 records, median of 7, ms; before to after; user with account, level 1; round 1 head)
| | one record | page of 1,000 | whole ledger |
|---|---|---|---|
| SQLite | 0.35 to 0.15 | 47.0 to 2.9 | 34.2 to 9.9 |
| Postgres | 23.9 to 6.0 | 349 to 19.6 | 96.6 to 24.4 |
| Postgres, `jit` off | 24.1 to 6.0 | 82.3 to 17.5 | 104 to 24.0 |

Per-row statement 18,783 to 6,051 bytes; `just pins`: `hidden-sql headroom: 13538 bytes (cap 20000, largest statement 6462)`.

## Mutants (199 targeted tests, SQLite)
Sentinel (`hidden_sql` answers None): 185 failed. All eleven killed: `lost` dropped 37; `rid IS NOT NULL` dropped 117; ANDed with a
source 29; one hop 10; constraint not followed 173; second hop reads the first id 103; NOT IN over NULL 3; draft part 110; per-row
without key 137; last lookup dropped 7; constraint condition dropped 8.

## Gates
Round 1 head `ce41d4005`: `just check` rc 0; tl-core `4804 passed, 10 skipped`; perf `6 passed`; tl-lake and the CLI check test
`293 passed`; `just pins` `252 passed`; `gate-pg` (both adapters): confidentiality halves `626 passed, 3 skipped` and `792 passed, 8 xfailed`,
kit `474 passed`, property `51 passed`. `just sqlite354`: the coordinator's run (this box's uv lacks CPython 3.12.16).
First build (`a5478f816`), not rerun in round 1: services group `1720`, techreg `520`, tl-api `2563`, tl-mcp `777, 1 skipped`, tl-cli, tl-lake,
tl-adapters `2415`, dev/tests `474`; `gate-pg` services and five modules `4531 passed, 1 skipped`. All module dirs in one session:
`182 failed, 5870 passed, 2 skipped, 6 errors`: 186 models cases (99 names equal B0's) and 2 schedule tests polluted by
`awp/tests/test_cwp.py:390` (DEFERRED). tl-web and tl-tui: the orchestrator's.
