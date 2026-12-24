# PF1 a page's class filter costs what the page holds, not what the ledger holds   kind: piece   review: full (security)   base: p2/register-t04-seed

Seen (T04 report): 2,000 more welds make the requisitions list go from 0.46-0.52 s to 1.07-1.19 s and the form templates list from 0.25-0.28 s to 0.53-0.62 s; neither
page holds one more row. Both use `confidentiality.not_hidden_each`, whose promise is a lookup for each row ("not by listing every hidden record of the ledger first").
The requisitions list pays it four times (once for each kind, 18.6 kB each).

## Find first (write it in the report before any fix)
`EXPLAIN QUERY PLAN` and the time of each part of `hidden_sql(only=...)` on the T04 ledger, with and without techreg, on SQLite and Postgres: which part scans (a set read of a source, a
hop of the chain without an index, a sub-select the planner builds whole)? Is it the same for `hidden_among`? Which list views use `not_hidden_each` in a statement that reaches many rows?

## Then the smallest fix, in this order of preference
1. In `tl_core/confidentiality.py`: the part that scans becomes a lookup (its key tied to `hr`, or an index that exists already). **The same ids are hidden for every viewer**: the text may
   change, the answer may not. The largest statement stays under 20,000 bytes and the headroom does not go under 1,403.
2. If a new index is needed: stop with `blk` and name it (schema change, owner).
3. Only if 1 cannot do it: the requisitions and form template lists read their page through `visible_rows`/`hidden_among` (one statement for the page, over all kinds).
No cache across requests. No check moved to after `LIMIT`. `remembered()` stays what it is.

## Proof
- Equality: for the five readers of the confidentiality walk and every record of the T04 demo ledger, old text and new text hide the same ids, single, batched and whole-set forms
  (`test_hidden_sql_equal_old.py`, `test_batched_equals_single.py` show how); on both databases.
- `just gate tests/perf` green: requisitions and form templates under 1 s with margin for both viewers; a second test in `tests/perf`: with 2,000 unrelated records more, the time of a
  requisitions page grows by less than a quarter, or its count of rows scanned does (choose what is stable, say why).
- Every other list of `VIEWS` before and after, in a table; none slower by more than 10%.

Allowed: `tl_core/confidentiality.py`, `tl_mod_requisitions/{views,api}.py`, `tl_mod_forms/views.py`, tests beside them, `tests/perf`, `tests/confidentiality`, the report.
Gate: `just check`; `just pins`; `just gate` on tests/confidentiality, tests/perf, tl-core hidden-SQL tests, requisitions, forms; `just gate-pg` on tests/confidentiality (its three parts, one
at a time) and requisitions. Mutants: sentinel plus one per part of the filter touched (a hidden record then shows).
Report: `docs/reports/P2-REGISTER/PF1.md`, <= 60 lines.
