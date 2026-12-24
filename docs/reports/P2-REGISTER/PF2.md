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
| technical_register | 0.11/0.11 | 1.01/1.01 | 0.37/0.37 | 1.64/1.49 | listed 2 times (total, page) |
| technical_register_welds | 0.11/0.11 | 1.09/1.06 | 0.38/0.39 | 1.48/1.53 | as above |
| permits | 0.10/0.10 | 1.31/0.93 | 0.32/0.28 | 1.40/1.44 | B: listed 2 times |
| punch | 0.10/0.10 | 1.05/1.37 | 0.29/0.28 | 1.43/1.29 | B: listed 2 times |
| scaffolds | 0.10/0.10 | 1.14/0.95 | 0.39/0.36 | 1.39/1.30 | kit register: listed 2 times |
| checklists | 0.10/0.10 | 1.04/0.94 | 0.31/0.29 | 1.24/1.36 | B: listed 2 times |
| materials_items | 0.10/0.10 | 1.23/1.00 | 0.28/0.22 | 1.16/1.26 | B: listed 2 times |
| cwps | 0.06/0.06 | 0.69/0.73 | 0.41/0.40 | 0.98/1.02 | B: listed once, and `hidden_among` |
| weekly_plans | 0.05/0.05 | 0.55/0.54 | 0.14/0.15 | 0.70/0.81 | B: listed once |
| clocks | 0.08/0.08 | 0.54/0.74 | 0.19/0.18 | 0.65/0.64 | B: listed once |
| threads | 0.05/0.05 | 0.49/0.70 | 0.16/0.13 | 0.71/0.56 | B: listed once |
| cwas | 0.05/0.05 | 0.66/0.58 | 0.13/0.16 | 0.58/0.58 | B: listed once |
| documents | 0.02/0.02 | 0.03/0.05 | 0.72/0.74 | 0.73/0.76 | not growth: PG planning, 20 statements |
| requisitions | 0.01/0.01 | 0.01/0.02 | 0.35/0.35 | 0.36/0.34 | not growth: PG planning |
| the other 9 | <= 0.02 | <= 0.06 | <= 0.27 | <= 0.25 | |
