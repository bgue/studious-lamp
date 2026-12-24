# PF3 the register lists and two trades of PF2   kind: piece   review: full (security)   base: p2/register

PF2 made eight lists flat in the size of the ledger. Left, seconds on its large ledger (44,615 records), SQLite / Postgres, and two trades
(`docs/reports/P2-REGISTER/PF2.md`, "Trade" and "Second piece"). Read that report and PF1's first; reuse PF2's large ledger recipe and its equality source (five readers, hidden rows of 15 types).

| Item | Today | Do |
|---|---|---|
| 1 technical_register, welds; scaffolds (all kit registers) | 1.1 / 1.6; 1.1 / 1.4 | the page through `visible_rows`; the total without listing the hidden set of the whole ledger (below) |
| 2 checklists, materials_items | 1.0 / 1.4; 1.2 / 1.3 | shape B as punch in PF2, on `t.id` and `p.id` |
| 3 cwps | 0.7 / 1.0 | shape B; `hidden_among` stays where it is |
| 4 iwps with many scope links | 3.9 s at 20,115 links (SQLite, demo ledger) | page first; then the scope counts of the page's IWPs in ONE statement, the filter a set limited to the records those links name (`hidden_sql(viewer, only=...)` with a sub-select on the page's links), not a test per link and not the whole set |
| 5 punch with many rows of its own | 1.32 s at 10,000 more (0.93 before PF2) | the same idea for the total: flat in the ledger, and per own row no dearer than before PF2 |

**Total of a kit register.** Matching rows minus the matching rows that are hidden, the hidden ones found by a set limited to the register's own table (`only=`), in the same statement or in one more; or a better way you measure.
The number shown never includes, and no field ever says, how many are hidden. Must hold when thousands of rows hidden from the reader come first in key order (PF2 measured 1.8 s against 1.4 there: this must not be slower than today).
**Statement pins** (orchestrator decision, 2026-12-24): `tests/kit/test_s4_same.py` (5) and scaffold `test_views.py` (4, list reads only) may go up by at most 2, with a comment that says why. The point of
those tests stays: the count does not depend on the number of rows for a reader who hides nothing on the page, and is bounded otherwise. No other expectation or budget is loosened.

## Targets, both databases, median of 5, viewers treyes and mokafor
- Large ledger: items 1 to 3 at most 0.5 s. Small ledger: none over 1.1 times its time today (10 ms of grace).
- Item 4: 25 IWPs with 115, 2,115, 5,115 and 20,115 links: never slower than the better of "old" and "new" in PF2's table by more than 1.2 times, and flat in the ledger.
- Item 5: at most 1.0 times PF2's "before" at 10,000 own rows, and flat in the ledger.
A target you cannot meet: say so with the numbers, keep the better form, go on.

## Hard rules
- Same rows, order, totals and has-more as today for the five readers, every filter, limit and offset, on both databases, with hidden rows in each list, also hidden rows first in key order, a page wholly hidden, an
  offset past the visible rows, and hidden scope items on a visible IWP. The filter is never applied after a `LIMIT` that a hidden row could use up.
- `tl_core/confidentiality.py`: what is hidden does not change; no text change. Cap 20,000 bytes and headroom 1,403 stay. A read made of two statements must see one state of the ledger (say why it does, both databases).
- No schema or index change (`blk`, name it). No cache across requests. SQL from constants and declared names only. No file of `tl_mod_models` or of the viewers; `test_web_imports.py` untouched. Refresh no baseline.
Tests: the perf step count for each changed list; a step test for scope links (item 4) and own rows (item 5); one hidden-row test for each changed list that fails when the filter names another column or is dropped.
Gate: `just check` and `just pins`; `just gate` tests/perf, tests/confidentiality, the hidden-SQL and kit-load tests, the changed modules (scaffold, techreg too); tests/kit and techreg in runs of their own;
`just gate-pg` the changed modules, techreg, scaffold and confidentiality parts 1 to 3, one part per background task (a task stops after 2 h). Known red: `test_the_alias_saving_keeps_headroom[user:treyes]`.
Mutants: sentinel plus at most 5. Report `docs/reports/P2-REGISTER/PF3.md`, <= 60 lines, before and after table first.

## Round 2: no count without the class filter outside the core (orchestrator, 2026-12-24)
Round 1 counts matching rows, hidden ones among them, in `kit/reads.py`, quality `views.py` and awp `iwp_views.py` to choose the form of the filter. `AGENTS.md` forbids a module read without the viewer's class filter and has no
exception; the spec above pointed there and was wrong. Rows may be looked at before the filter in one place only, the core's own filter code, as `visible_rows` does.
1. `tl_core/confidentiality.py`: replace `not_hidden_for(id_expr, rows, viewer)` by one that takes the connection, the id expression, the statement's own `FROM ... WHERE ...` (constants and binds only) and its parameters. It
   makes the count itself, bounded (`SELECT COUNT(*) FROM (SELECT 1 ... LIMIT EACH_ROWS_MAX + 1)`), and returns only `(clause, params)`. The count is not returned, logged, raised or kept. A viewer who hides nothing (system) costs
   no count. No text of `hidden_sql` changes; headroom stays 1,403.
2. `kit/reads.py` and punch use it. `not_hidden_for` with a number, and every count without the filter in a module or in the kit, are gone. A list by reference filter (`by_ref`) stays as it is.
3. `iwp_list`: drop `_many_links`. Read the page always without counts, then the counts of the page's IWPs in one statement through the new function. Drop the comment that now stands twice in `_iwp_rows`, and what `uncounted` no longer needs.
   If this is slower than round 1 by more than 1.2 times at 115 links, say so with the numbers and keep it.
4. Tests: the function returns no number and its count is bounded (rows well over the cap: the count reads at most cap + 1); a test that captures the statements of the kit list, punch and `iwp_list` and fails when one
   reads `cur_core_record` or the list's own table without the filter, but for the bounded count. Both forms stay tested.
5. Accepted by the orchestrator, no work: the missed targets of deviations 4, 5 and 6 (all faster than before PF2 or under 1 s) and the rewritten text pin of deviation 2. The open question: no change to the subject chain now.
Re-run: `equal.py` and `own.py` of round 1 (scratchpad `pf3/`) against the base on both databases; `just check`, `just pins`; `just gate` tests/perf, tests/confidentiality/test_list_rows_pf2.py, the hidden-SQL tests, awp, quality,
scaffold; tests/kit and techreg in runs of their own; `just gate-pg` awp, quality, scaffold, techreg and the confidentiality part that holds the list tests. Mutants: sentinel plus 2 (cap dropped; clause dropped). Update the report's tables and
deviations in place, <= 60 lines.
