# PF2 the other lists on a project ten times the demo   kind: piece   review: full (security)   base: p2/register

PF1 cut two lists from 1.2 s to 0.01. Others also grow with records they do not show (`docs/reports/P2-REGISTER/PF1.md`, "Found"). They pass the 1 s budget at 4,613 records. A real unit has
30,000 to 100,000 register items, so what counts is how they stand there.

## Step 1: measure, write the table, commit
A scratch copy of the T04 demo ledger with about 40,000 more unrelated records (register items through plain rows in the tables a list reads; say how), SQLite and Postgres. Every list of `VIEWS` in
`tests/perf/test_budget.py`, both viewers, median of 5: small ledger, large ledger. For each list over 0.3 s on the large one: which statement, and why (the plan), in one line.

## Step 2: fix, worst first, by the cause
| Shape | Fix |
|---|---|
| A. `not_hidden_each` runs before the list's own table narrows the rows (form_submissions, work_orders, more?) | as PF1: own table first, the filter names its id |
| B. `not_hidden` (the whole hidden set, listed for each statement) in a list that holds few rows | the own table narrows the rows first and `not_hidden_each` names its id; or `visible_rows` / `hidden_among`, which exist for this |
| C. a join or sort without an index, or a read of all records in Python | the plain fix; a new index or column is a stop: `blk`, name it (schema, owner) |
The register's own lists (`kit/reads.py`) may hold most of the ledger: there a page of 200 must not cost the whole set (`visible_rows` reads a page and looks wider only when rows are hidden).
Target on the large ledger: every list under 1 s on both databases; none over 1.1 times its time today on the small one. Stop at the target: no list that already meets it is rewritten. If more than
eight lists need a change, do the worst eight and leave the rest as a table for a second piece.

## Hard rules
- The hidden set does not change for any viewer: same rows, same order, same totals as the old text, for the five readers, every filter, limit and offset, on both databases, with rows made hidden in
  each list. Totals and counts never tell of a hidden row. The filter stays inside the statement or in the core's own helper, never after a `LIMIT` that a hidden row could use up.
- `tl_core/confidentiality.py`: no change of what is hidden; a text change only if step 1 shows the need, and then with PF1's proof. Cap 20,000 bytes and headroom 1,403 stay.
- No cache across requests. No file of `tl_mod_models` or of the viewers. `test_web_imports.py` untouched.
Tests: the perf test's step count (PF1) for each changed list; for each changed list one hidden-row test that fails when the filter names another column.
Gate: `just check`; `just pins`; `just gate` tests/perf, tests/confidentiality, `tl-core` kit and hidden-SQL tests, tests/kit in a run of its own, the changed modules; `just gate-pg` the changed modules and
tests/confidentiality parts 1 to 3 (one at a time). Mutants: sentinel plus one per changed list.
Report `docs/reports/P2-REGISTER/PF2.md`, <= 70 lines, with both tables.
