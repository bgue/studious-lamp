# P2-REGISTER-PF2: the other lists on a project ten times the demo

## Step 1: measured before any change (`e41702c6a`)
Large ledger: a copy of the full demo ledger plus 40,000 register items as plain rows in `cur_core_record` and
`cur_techreg_item` (one internal P200 weld cloned, new id and key, no parent): 44,615 records. No `ANALYZE` on
SQLite (the product runs none), `ANALYZE` on Postgres. Seconds, median of 5, treyes/mokafor, load 2.9 to 3.9.
| list | SQLite small | SQLite large | PG small | PG large | why (over 0.3 s on large) |
|---|---|---|---|---|---|
| form_submissions | 0.58/0.59 | 7.12/6.87 | 0.18/0.18 | 0.19/0.17 | A: record of the view read first, filter run for every record |
| work_orders | 0.42/0.43 | 5.81/5.91 | 0.14/0.11 | 0.14/0.13 | A: `SEARCH r(scope)` outer, filter run for every record |
| inspections | 0.25/0.25 | 2.52/2.45 | 0.56/0.53 | 2.06/1.82 | B: hidden set listed 6 times (`SCAN hr`) |
| materials_stock | 0.15/0.15 | 1.50/1.59 | 0.37/0.34 | 2.28/2.25 | B: listed 3 times |
| iwps | 0.14/0.15 | 1.49/1.69 | 0.49/0.42 | 2.17/1.81 | B: listed 3 times |
| isolations | 0.16/0.16 | 1.50/1.65 | 0.51/0.51 | 2.03/1.92 | B: listed 3 times (count, page, depends) |
| technical_register (welds alike) | 0.11/0.11 | 1.01/1.01 | 0.37/0.37 | 1.64/1.49 | listed 2 times (total, page) |
| permits | 0.10/0.10 | 1.31/0.93 | 0.32/0.28 | 1.40/1.44 | B: listed 2 times |
| punch | 0.10/0.10 | 1.05/1.37 | 0.29/0.28 | 1.43/1.29 | B: listed 2 times |
| scaffolds | 0.10/0.10 | 1.14/0.95 | 0.39/0.36 | 1.39/1.30 | kit register: listed 2 times |
| checklists | 0.10/0.10 | 1.04/0.94 | 0.31/0.29 | 1.24/1.36 | B: listed 2 times |
| materials_items | 0.10/0.10 | 1.23/1.00 | 0.28/0.22 | 1.16/1.26 | B: listed 2 times |
| cwps | 0.06/0.06 | 0.69/0.73 | 0.41/0.40 | 0.98/1.02 | B: listed once, and `hidden_among` |
| weekly_plans, clocks, threads, cwas | 0.05/0.08 | 0.49 to 0.74 | 0.13/0.19 | 0.56 to 0.81 | B: listed once |
| documents, requisitions | <= 0.02 | <= 0.05 | 0.35 to 0.74 | 0.34 to 0.76 | not growth: PG planning; the other 9 are under 0.3 |

## Step 2 (status: done; one known red, `test_the_alias_saving_keeps_headroom[user:treyes]`)
### Deviations first
1. Left out of the worst eight: `technical_register` (7th by time). A page read by `visible_rows` adds two
   statements, and `tests/kit/test_s4_same.py` (5) and scaffold `test_views.py` (4) pin the count. The change was
   built, failed both, and was reverted. `scaffolds` is the same code. Permits and punch took the two places.
2. `materials_stock` looks up the distinct lot, location and item ids its balances name (`x.id IN (...)`), not the
   row's columns: per row it was 0.19 s against 0.15 s today on the small SQLite ledger.
3. `tl_core` unchanged: hidden set, cap, `hidden_sql` (largest 18,597 bytes, headroom 1,403). No schema or index
   change. A list statement with three filters is 56 kB (43 before).
### Changed (A: own table first; B: per row, not the whole set)
`form_submissions`, `work_orders` (A); `inspections`, `iwps`, `isolations`, `permits`, `punch` (B);
`materials_stock` (2). `CROSS JOIN` is in the lists only; the detail reads that share a filter use the new one.
| after, s (treyes/mokafor) | SQLite small | SQLite large | PG small | PG large |
|---|---|---|---|---|
| form_submissions | 0.01/0.01 | 0.01/0.01 | 0.17/0.18 | 0.18/0.17 |
| work_orders | 0.01/0.01 | 0.01/0.01 | 0.12/0.14 | 0.12/0.12 |
| inspections | 0.02/0.02 | 0.03/0.03 | 0.31/0.24 | 0.30/0.25 |
| materials_stock | 0.04/0.04 | 0.04/0.04 | 0.20/0.23 | 0.25/0.21 |
| iwps | 0.04/0.04 | 0.04/0.06 | 0.15/0.17 | 0.17/0.15 |
| isolations | 0.02/0.02 | 0.03/0.03 | 0.28/0.28 | 0.28/0.29 |
| permits | 0.01/0.01 | 0.01/0.01 | 0.18/0.17 | 0.16/0.16 |
| punch | 0.01/0.01 | 0.01/0.01 | 0.19/0.17 | 0.20/0.18 |
None is over 1.1 times its time today on the small ledger (`work_orders` PG alone, median of 15: 0.11 > 0.11).
### Trade (orchestrator decision: `iwp_list` accepted as is)
The scope count tests each link's `t`: it beats the set form up to about 1,500 scope links on a page of 25 IWPs
(about 60 per IWP) and loses above. Reviewer, SQLite, treyes, demo-size ledger, s as old / new / set for `t` only: 115 links 0.21/0.05/0.07; 2,115 0.24/0.36/0.10; 5,115
0.47/0.87/0.16; 10,115 0.68/1.67/0.19; 20,115 0.82/3.90/0.31. The set form grows with the ledger (estimated 0.5 s
SQLite on the large one). Punch has the same trade: with 10,000 more rows of its own, SQLite 0.93 old, 1.32 new.
### Second piece (seconds on the large ledger, SQLite / PG)
| item | today | what it needs |
|---|---|---|
| technical_register (welds), scaffolds (kit) | 1.1 / 1.6, 1.1 / 1.4 | 2 more statements allowed in the two pins (measured 0.8 / 0.75), and a count of hidden matches: thousands hidden first in key order cost 1.8 against 1.4 |
| checklists, materials_items | 1.0 / 1.4, 1.2 / 1.3 | B: as punch; on `t.id` and `p.id` |
| cwps | 0.7 / 1.0 | read 1.02 once on PG, 0.89 later |
| iwps, many scope links; punch, many own rows | see Trade | count the links of the page's IWPs with a filter set limited to those links; flat in the ledger and in the links; punch flat in its own rows |
### Equality and mutants
A test source hides rows of 15 record types (restricted, privileged with and without a named reader, unknown
class). Five readers; old (`e41702c6a`) against new views, every filter, limit and offset: 890 calls on each of
SQLite and Postgres, 0 differ, every list with hidden rows. `test_list_rows_pf2.py` hides an id in each column a
filter names (both databases; the old views pass it). The perf step test fails on the old views. Mutants: sentinel
(work orders answers nothing) and one per list (filter on another column), 8/8 killed.
### Gates
`just check` green (load 3.3); `just pins` 19 entries PASS; `tests/kit` 318 passed 3:13 (load 2.0).
`just gate` (perf, confidentiality, hidden-SQL and kit-load files, the six changed modules): 1 failed (the known
red), 2600 passed, 2 skipped, 4 xfailed, 39:02 (load 1.9 to 3.4); perf slowest 0.19 s.
`just gate-pg`, one part at a time (load 0.8 to 3.2): confidentiality 1 to 3: 268 (8:36), 355 and 3 skipped (23:53),
299 (14:38); forms 927 (12:25); requisitions 98 (2:16); quality 414 (5:52); awp 677 and 3 skipped (23:21);
materials 97 (4:27); permits 1114 (13:47).
The 10:43 permits run gave no result: the task running all the parts hit its 2 h limit; rerun on its own.
### Mutants
Sentinel (work orders answers nothing) killed. One per list, the filter on another column: 8/8 killed.
