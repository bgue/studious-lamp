# P2-REGISTER-PF1: a page's class filter costs what the page holds (status: done; one known red)
## Deviations first
1. `tl_core/confidentiality.py` is unchanged, and `visible_rows`/`hidden_among` (preference 3) was not used: the
   two list statements change only their join order and the column the filter names. The check stays
   in SQL, before `LIMIT`.
2. `requisition_list` also adds `t.scope = :scope` (the table's index), beside the kept `r.scope`.
3. The second perf test counts SQLite virtual machine steps, not time: the count does not move with load.
4. `gate-pg`: the `tests-confidentiality-paths` and `-twin` parts not run (the spec names three parts).
## Found (SQLite, the T04 full ledger 4,613 records; "without" = no techreg, 2,491)
- No part of `hidden_sql(only=)` scans: the chain hops and every source, child, also and draft test are
  primary key lookups (the own-draft set is one uncorrelated read). Each part alone over every record:
  145 to 180 ms (91 to 105 without); all parts 235 ms (117). The cost is the 44-join chain per record.
- The plan: `r` (`cur_core_record`) is the outer loop (`SEARCH r ... (scope, voided)`, templates `SCAN r`),
  so the correlated `NOT IN` runs for every record of the scope before the kind table is joined.
- `hidden_among` is not affected (`x.id IN (ids)` drives by primary key). 
- Nor was Postgres: its old plan ran the filter on joined rows only (`loops=8`), so no per-part times there.
- Same shape (`not_hidden_each` on the record, read first): form_submissions, work_orders. Not changed here.
- Other lists whose time grows with unrelated records, cause not found: inspections, iwps, isolations, punch,
  checklists, scaffolds, permits, materials_stock, materials_items, clocks, threads, cwas, cwps, weekly_plans.
  Those the review read (inspections, iwps, cwas, punch, isolations, kit registers) use the set form
  `not_hidden`, which this change would not help (review F1). PF2.
## Fix
`FROM <own table> CROSS JOIN <record or view> WHERE id = id` (SQLite keeps that order; to Postgres it is
an inner join; SQLite 3.45 still reads the record first for the flattened template view, but runs the filter for the
templates only) and `not_hidden_each` names the own table's id (`t.id`, `f.id`), equal by the join.
Steps of the requisition statements: 15.5M (without) and 30.9M (full) before, 37,700 for both after
(measured without `t.scope`). Largest statement 18,597 bytes, headroom 1,403, both unchanged (`just pins`).
## Lists, ms before > after, full ledger, median of 11 (load 1.8 to 2.5)
| list | treyes | mokafor | list | treyes | mokafor | list | treyes | mokafor |
|---|---|---|---|---|---|---|---|---|
| records | 49 > 49 | 32 > 34 | rfis | 18 > 12 | 12 > 13 | inspections | 255 > 259 | 258 > 249 |
| isolations | 164 > 161 | 242 > 165 | requisitions | 1216 > 11 | 1284 > 11 | form_templates | 636 > 7 | 637 > 6 |
| tags | 14 > 14 | 8 > 8 | commercial | 2 > 2 | 2 > 2 | checklists | 107 > 101 | 101 > 101 |
| cwas | 58 > 50 | 74 > 53 | work_orders | 449 > 428 | 435 > 429 | form_submissions | 600 > 594 | 617 > 565 |
| documents | 28 > 29 | 20 > 20 | threads | 51 > 51 | 52 > 52 | scaffolds | 103 > 105 | 110 > 106 |
| cwps | 64 > 61 | 64 > 73 | materials_stock | 150 > 150 | 152 > 157 | technical_register | 110 > 110 | 113 > 167 |
| transmittals | 1 > 1 | 1 > 1 | clocks | 82 > 83 | 86 > 84 | permits | 103 > 102 | 104 > 108 |
| iwps | 151 > 148 | 150 > 153 | materials_items | 105 > 102 | 100 > 103 | technical_register_welds | 113 > 113 | 116 > 167 |
| correspondence | 10 > 11 | 10 > 10 | punch | 101 > 105 | 105 > 103 |  | |  |
| constraints | 13 > 13 | 19 > 13 | weekly_plans | 52 > 51 | 51 > 54 |  | |  |
Only requisitions and form_templates changed code. `technical_register*` as mokafor reads 48% slower in this
run: run alone, old and new give 105 to 108 ms (twice each), and a later full run gave 108 and 111 ms. Other
differences above 10% (cwps 64 > 73) also vanished alone (61 to 69). Without techreg: requisitions 552 to 11,
form_templates 311 to 7 (first run, load 1.4 to 2.4).
## Equality
Scratch copies of the full ledger, SQLite and Postgres, with 9 requisitions pointed at a privileged, a
restricted correspondence item and a restricted document, and one named reader added. Five readers, 4,613
records: hidden 64 / 11 / 11 / 57 / 64 (plain, controller, admin, named, agent); whole set = `hidden_among` =
`not_hidden_each` for every record; `is_hidden` every record (SQLite), 35 to 44 sampled (Postgres). Old against
new views: 45 list calls per database, same rows and totals. `hidden_sql` text equals the base's.
## Gates (times with load), on the fix commit `d9a4f3854`
- `just check` green (8 min, load 2.0 to 1.5). `just pins`: 19 entries PASS.
- `just gate` (confidentiality, perf, three tl-core hidden-SQL files, requisitions, forms): 1 failed,
  1190 passed, 4 xfailed, 28:42 (load 1.4 to 3.8). The failure is the known
  `test_the_alias_saving_keeps_headroom[user:treyes]` (1,403 under 1,500). Perf slowest: 0.71 s.
- `just gate-pg`: confidentiality-1 268 passed 7:42; -2 355 passed, 3 skipped, 21:51; -3 283 passed 13:03;
  mod-requisitions 98 passed 2:17 (load 1.8 to 4.3).
## Mutants
Sentinel (list returns nothing) killed. Requisitions: filter dropped, filter on another column. Templates:
filter dropped, filter on another column, total unfiltered. 5/5 killed. The two requisition mutants first
survived: +1 test (the list leaves out a requisition of a hidden subject, before the limit). No source hides
a template today, so the template test hides one by replacing the clause.
Open: should the other lists above get the same change (`work_order_list` is in an allowed file)?
