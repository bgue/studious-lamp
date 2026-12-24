# P2-REGISTER-PF3: the register lists and two trades of PF2

Large ledger: PF2's recipe (44,615 records). Seconds, median of 5, treyes/mokafor, load 0.6 to 2.3. Before is `0d56530ab`.
| list | SQLite small | SQLite large | PG small | PG large |
|---|---|---|---|---|
| technical_register | .12/.12 > .06/.06 | 1.44/1.31 > **.55/.56** | .43/.38 > .22/.22 | 1.46/1.34 > **.91/.84** |
| technical_register_welds | .12/.12 > .09/.06 | 1.28/1.17 > **.58/.57** | .41/.38 > .23/.23 | 1.46/1.39 > **.77/.98** |
| scaffolds | .11/.12 > .01/.01 | 1.00/1.06 > .01/.01 | .38/.38 > .18/.16 | 1.50/1.35 > .17/.17 |
| checklists | .10/.16 > .01/.00 | 1.06/1.07 > .01/.01 | .31/.30 > .16/.17 | 1.22/1.36 > .17/.18 |
| materials_items | .11/.11 > .04/.04 | 1.17/1.12 > .04/.05 | .30/.24 > .14/.17 | 1.23/1.23 > .17/.14 |
| cwps | .07/.10 > .02/.02 | .53/.70 > .02/.02 | .46/.40 > .32/.34 | 1.08/.98 > .38/.36 |

Item 4, 25 IWPs, treyes; PF2's "old" (before PF2) / "new" (PF2) / now:
| links | SQLite small | PG small | SQLite large | PG large |
|---|---|---|---|---|
| 115 | .15/.04/.04 | .28/.12/**.18** | 1.5/.05/.04 | 1.8/.16/.18 |
| 2,115 | .24/.35/.09 | .50/.31/.35 | 2.2/.41/**.55** | 2.0/.28/**.83** |
| 5,115 | .62/1.19/.18 | .60/.63/.39 | 1.9/.94/.67 | 2.1/.56/**.87** |
| 20,115 | .90/3.4/.41 | 1.49/2.42/.58 | 2.2/3.7/1.05 | 2.6/1.59/.93 |

Item 5, punch, treyes, before PF2 / PF2 / now:
| own rows added | SQLite small | PG small | SQLite large | PG large |
|---|---|---|---|---|
| 500 | .12/.06/.03 | .28/.27/.14 | 1.16/.05/.03 | 1.26/.25/.14 |
| 10,000 | .34/1.29/.15 | .47/4.64/.32 | 1.49/.83/.58 | 1.84/7.69/.82 |

## Deviations first
1. No statement pin was raised. The total of a kit list and of punch is counted by the page statement itself (`COUNT(*) OVER ()` over the filtered rows), not through `visible_rows` and a second count. A third statement only for an offset past the last row.
2. `tests/kit/test_k1_ref_filter.py`, text pin of a list without a reference filter (2 cases): rewritten to the new text, as exact as before. Not one of the pins the orchestrator named; the text had to change.
3. The set limited by `only=` to the register's or the links' rows was not used. On Postgres its plan is too dear (0.3 to 0.9 s of planning; 5 to 6 s with the IWP ids). The form is chosen by the number of rows: up to 1,000 each row's record is looked up, above that the ledger's set is listed once (`confidentiality.not_hidden_for`, 14 new lines, no SQL text changed; headroom 1,403 as before).
4. Targets missed: technical_register and welds on large (SQLite by .05 to .08, PG .77 to .98): the total must list the ledger's set once. Items 4 and 5 are not flat in the ledger above 1,000 links or own rows.
5. Item 4 also missed: PG small at 115 links .18 against .12 (same page statement text, one short count before it; cause not found), and large ledger at 2,115 to 5,115 links (table). On SQLite alone the `only=` form met all of it (.013 to .26, flat); it needs a dialect choice in core, or a change in `confidentiality.py`.

## What changed
Kit lists, punch: own table first; a first count without the viewer's filter chooses the form and is never returned.
Checklists, material items (`t.id`, `p.id`), CWPs: own table first, filter by row. `hidden_among` of CWP areas as before.
IWPs: with over 1,000 scope links in the project, the page is read without counts and one statement counts for the page's IWPs; else as before.
The statements see one state: a read unit of work is one snapshot (SQLite `BEGIN` in WAL, PG `REPEATABLE READ`); a write transaction holds the ledger lock.

## Equality, tests, mutants
Base against new, five readers, rows of 15 types and register items hidden (first in key order too), limits and offsets (past the visible rows), filters; also with the form forced by row and by set: 1,295 calls on SQLite and 1,295 on Postgres (small ledger), 0 differ. On PG `cwp_detail` raises the same error both ways (activities not in the copy).
Tests: `test_list_rows_pf2.py` (kit registers and punch in both forms, checklists, items, CWPs, IWP counts in both forms); perf step tests for each changed list, and one that many own rows and links look for the hidden records once. VM steps do not rank the two forms (the set form takes more steps and less time), so that test guards "once", not speed.
Mutants: sentinel (kit list answers no row) killed; 5/5 killed (kit, punch, items, CWPs on another column; IWP count filter dropped).

## Gates
`just check` green; `just pins` 19 entries PASS, headroom 1,403.
`just gate` (perf, confidentiality, hidden-SQL, kit-load, awp, materials, quality, scaffold): 1 failed (the known red `test_the_alias_saving_keeps_headroom[user:treyes]`), 1590 passed, 2 skipped, 4 xfailed, 37:18. `tests/kit` 318 passed; techreg 411 passed.
`just gate-pg`, one part at a time: confidentiality 1 to 3 green (2: 355 passed, 3 skipped, 27:46; 3: 319, 15:41); awp 677 and 3 skipped (25:34); materials 97 (4:49); quality 414 (6:31); scaffold 306 (22:27); techreg 689 (19:33). Confidentiality 1: 268 passed, 9:03.

## Open
Should item 4 (and a flat total for large registers) get a chain limited to the rows asked about, inside `confidentiality.py`?
