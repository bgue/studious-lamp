# P2-TOOLS-PG4 report: long statements stay prepared on a Postgres connection

## Deviations
1. **Memory** (changed by fix round 1): at most 8 statements a connection, about 7 MB each, 57 MB when full; up to about 570 MB over the 10 connections of a pooled engine.
2. A prepared statement the server will not run again (0A000 "cached plan must not change result type" after DDL, 26000 after DEALLOCATE) raises the driver's ordinary error **once**, then runs unprepared on that connection. Its slot stays taken: nothing is evicted or renamed. Only long `SELECT *`-like texts can meet 0A000.
3. SQLAlchemy's pg8000 dialect uses `pg8000.legacy`, not `dbapi`: the module replaces `legacy.Cursor.execute` and repeats its error translation (a test compares both paths).
4. A `WITH` text holding `insert into`, `delete from`, `merge into` or `update ... set` (even in a literal) takes the driver's path.
5. A few direct `pytest` runs of the new test file were made while writing it, outside `just gate`.
6. `CreateTravelers` is not merged here: measured with 100 `CreateTraveler` in a script.

## What was built
- `tl_adapters/postgres/prepared.py`, installed by `make_engine`: `do_execute` listener; `SELECT` / `WITH` with parameters, >= 4,000 characters; second run on a connection prepares (`prepare_statement` / `execute_named`), values only as binds. Key: exact text + type oids; at most 32; state on the driver connection.
- `TL_PG_PREPARE=off`; missing pg8000 attribute: no listener, one warning, a test fails. README and `run-on-postgres.md`.
- Two viewers: at the same level the text is equal and account/actor are binds; another level changes the text (classes are literals). Test proves both.

## Measured (same box, `TL_PG_PREPARE=off` -> on)
| What | Before | After |
|---|---|---|
| `is_hidden`, demo ledger (4615 records), 40 ids, pooled connection, median | 69.5 ms | 2.1 ms (min 1.8) |
| 15 / 100 `CreateTraveler`, one pooled factory (as the server) | 3.2 / 21.3 s | 1.2-1.5 / 5.8-6.6 s |
| the same, a new engine for each command (test helper, CLI-like) | 3.3 / 21.4 s | 3.2 / 21.3 s (no gain) |
| api walk case `test_no_get_route...[postgres-ctl]` (all five) | 100 s (79-100) | 50 s (32-50) |
| `just gate-pg` api walk, whole file | 1059 s | 794 s |
| `just gate-pg tests/services` | 555 s | 591 s (no gain) |
| `just gate-pg packages/tl-modules/route/tests` | 866 s | 785 s |
| server memory of a connection, 0 -> 32 statements | 2 MB | 222 MB |

Gain needs a connection that runs the same text again; tests that build an engine per call do not get it.

## Gate
- `just check` green (under the pyright lock); `just pins` 19 entries PASS (headroom warning 1217 < 2500, existing: `confidentiality.py` untouched).
- `just gate packages/tl-adapters tests/services packages/tl-modules/route/tests`: 1344 passed.
- `just gate-pg`: tl-adapters 454; tests/services 1205; route 430; api walk 94; mcp walk 16; tests/query 616. All passed.

## Tests and mutants
`packages/tl-adapters/tests/test_postgres_prepared.py` (44). Sentinel (never prepares): killed, 24 failed. 5/5 killed: values quoted into the text (13 failed); key without oids (1); key without text (5); entry kept after a failed prepare (1); switch ignored (3).

## Open
- After a deploy whose projection rebuild adds columns under a running process, one request per connection can fail (deviation 2); restarting processes avoids it.
- With the switch wrongly left on behind a pooler, a same-named statement is decoded with the column list this client described; sessions whose tables differ in type under another `search_path` are not covered.

## Blocked
Nothing.

## Fix round 1
Deviations: the `UnicodeEncodeError` branch of `_classify` is folded into the wider F2 rule; the figures above this section are of the cap of 32; a few direct `pytest` runs outside `just gate`.
- F1: own prepare, name `tl_` + SHA-256(oids, `$n` text); 42P05 gives a `None` entry and one error. A statement made whose describe then failed (a timeout) also meets 42P05 once.
- F2: every non-`pg8000.Error` drops the connection. F3: cap 8, 4 kept for the check. F4, F6, docs done. F5: the comment went with the counter code.
- Tests: `test_swapped_sessions_*`, `test_a_name_*`, `test_a_value_that_will_not_convert_drops_the_connection`, `test_at_most_8_*`, `test_the_single_record_check_keeps_its_slots`, `test_checks_may_use_all_8_*`, `test_after_a_statement_timeout`, `test_after_a_rolled_back_savepoint`.
- Measured (load 2 to 4): `is_hidden` median 2.48 ms (min 1.68; off 76.6); 100 `CreateTraveler` 8.3-9.4 s (off 24.9; cap set to 32 on the same box: 8.3, cap 8: 8.6); memory 1.3 -> 56.9 MB with 8 held.
- Gates: `just check` green; `just pins` 19 PASS (same headroom warning); `just gate` adapters + services 1127 passed; `just gate-pg` the same 1669 passed; api walk 94 passed in 921 s (794 s before this round, not re-timed against it).
- Mutants: sentinel killed (31 failed); names back to the counter (3 failed), `_classify` line removed (4), reservation removed (2). Route tests, mcp walk and tests/query on Postgres were not run again.
