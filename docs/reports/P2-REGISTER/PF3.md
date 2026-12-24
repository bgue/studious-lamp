# P2-REGISTER-PF3: the register lists and two trades of PF2

Large ledger: PF2's recipe (44,615 records). Seconds, median of 5, treyes/mokafor, load 0.9 to 1.9. Before is `0d56530ab` (round 1's run); after is round 2 (`25a2958e7`, ledger built again).
| list | SQLite small | SQLite large | PG small | PG large |
|---|---|---|---|---|
| technical_register | .12/.12 > .06/.08 | 1.44/1.31 > **.81/.80** | .43/.38 > .27/.27 | 1.46/1.34 > **.88/.62** |
| technical_register_welds | .12/.12 > .10/.08 | 1.28/1.17 > **.80/.79** | .41/.38 > .23/.27 | 1.46/1.39 > **.64/.69** |
| scaffolds | .11/.12 > .01/.01 | 1.00/1.06 > .01/.01 | .38/.38 > .19/.17 | 1.50/1.35 > .17/.17 |
| checklists | .10/.16 > .01/.01 | 1.06/1.07 > .01/.01 | .31/.30 > .17/.17 | 1.22/1.36 > .17/.16 |
| materials_items | .11/.11 > .06/.05 | 1.17/1.12 > .06/.06 | .30/.24 > .17/.16 | 1.23/1.23 > .16/.14 |
| cwps | .07/.10 > .03/.03 | .53/.70 > .03/.03 | .46/.40 > .36/.37 | 1.08/.98 > .35/.34 |

Register and welds, round 1's code against round 2's in turn on one ledger (median of 9, both databases and sizes): 0.90 to 1.18 times, same answers. SQLite large read .64 to .83 for both, so .80 against round 1's .55 is the run, not the change.

Item 4, 25 IWPs, treyes; PF2's "old" (before PF2) / "new" (PF2) / round 2:
| links | SQLite small | PG small | SQLite large | PG large |
|---|---|---|---|---|
| 115 | .20/.04/.02 | .31/.14/**.22** | 2.1/.06/.03 | 2.0/.16/**.25** |
| 2,115 | .24/.41/.13 | .48/.29/.32 | 2.1/.43/**.70** | 2.6/.37/**.82** |
| 5,115 | .32/.91/.15 | .50/.54/.36 | 1.9/1.23/.87 | 2.6/.61/**.93** |
| 20,115 | 1.02/4.3/.45 | 1.59/2.32/.62 | 2.2/3.1/.71 | 2.5/1.67/1.04 |
At 115 links round 2 against round 1, median of 25: SQLite .48 to .52 times, PG .99 to 1.08.

Item 5, punch, treyes, before PF2 / PF2 / round 2:
| own rows added | SQLite small | PG small | SQLite large | PG large |
|---|---|---|---|---|
| 500 | .16/.08/.03 | .31/.24/.12 | 1.20/.09/.04 | 1.62/.26/.15 |
| 10,000 | .29/1.31/.21 | .52/5.43/.34 | 1.56/1.23/.84 | 1.73/7.97/.86 |

## Deviations first
1. No statement pin was raised. The total of a kit list and of punch is counted by the page statement itself (`COUNT(*) OVER ()` over the filtered rows), not through `visible_rows` and a second count. A third statement only for an offset past the last row.
2. `tests/kit/test_k1_ref_filter.py`, text pin of a list without a reference filter (2 cases; rewritten in round 1): the first statement is now the core's bounded count, asserted as exactly; the test also records the core's `text` calls to see it.
3. The new test that no list statement reads rows without the filter allows one read besides the bounded count: the kit's keys and titles of referenced records, by id, after `hidden_among` took the hidden ids out (as before PF3). It asserts that no hidden id is among them.
4. The set limited by `only=` to the register's or the links' rows was not used: on Postgres its plan is too dear (0.3 to 0.9 s of planning; 5 to 6 s with the IWP ids). Up to 1,000 rows each row's record is looked up, above that the ledger's set is listed once. No text of `hidden_sql` changed; headroom 1,403.
5. Targets missed, accepted by the orchestrator: register and welds on large (the total lists the ledger's set once); items 4 and 5 are not flat in the ledger above 1,000 links or own rows; item 4 against PF2 at 115 links on PG and at 2,115 to 5,115 on large (tables).

## What changed
`confidentiality.not_hidden_for(conn, id_expr, rows_sql, params, viewer=None) -> (clause, params)` (round 2): it counts the statement's own `FROM ... WHERE` itself, no further than 1,001 rows, chooses the form, and returns the clause only; a viewer who hides nothing costs no count. No module or kit statement counts rows without the filter.
Kit lists, punch: own table first, filter through that function. Checklists, material items (`t.id`, `p.id`), CWPs: own table first, filter by row. `hidden_among` of CWP areas as before.
`iwp_list`: always reads the page without counts, then one statement counts for the page's IWPs. `iwp_detail` as before.
The statements see one state: a read unit of work is one snapshot (SQLite `BEGIN` in WAL, PG `REPEATABLE READ`); a write transaction holds the ledger lock.

## Equality, tests, mutants
Round 2 re-run: base against new, five readers, rows of 15 types and register items hidden (first in key order too), limits, offsets, filters, in the default form and forced by row and by set: 1,295 calls on SQLite and 1,295 on PG (small ledger), 0 differ. On PG `cwp_detail` raises the same error both ways (activities not in the copy). Own rows and scope links added: same answers as before PF2, PF2 and round 1.
Tests: `test_list_rows_pf2.py` (each changed list with hidden rows, both forms; the count is bounded, returns no number, and is skipped for the system viewer; no list statement reads rows without the filter); perf step tests for each changed list and for many own rows and links.
Mutants, round 1: sentinel and 5/5 killed (kit, punch, items, CWPs on another column; IWP count filter dropped). Round 2: sentinel killed, 2/2 killed (cap dropped; clause dropped).

## Gates
Round 2, at `25a2958e7`: `just check` green; `just pins` 19 entries PASS, headroom 1,403.
`just gate` (perf, list-rows, hidden-SQL, awp, quality, scaffold): 1 failed (the known red `test_the_alias_saving_keeps_headroom[user:treyes]`), 999 passed, 2 skipped, 11:09. `tests/kit` 318 passed; techreg 411 passed.
`just gate-pg`: awp 677 and 3 skipped (26:24); quality 414 (6:32); scaffold 306 (21:35); techreg 689 (20:05); confidentiality 3, which holds the list tests, 337 passed (16:56). Quality and scaffold ran one after the other in one background task.
Round 1 (`7b6feed3f`) also ran materials and confidentiality 1 and 2, green on both databases; round 2 changed no materials code.

## Open
None. The chain limited to the rows asked about (inside `confidentiality.py`) is not to be changed now.
