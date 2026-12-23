# SP1 Postgres tests: no TLS on the loopback, a ready-made schema   kind: piece   review: full   base: p2/register

## Measured (2026-12-23, `techreg/tests/test_set_class.py`, 4 tests, loaded box)
21 s as is; 11 s without TLS. 82 connections cost 58 ms each with TLS. `create_schema` costs about 1 s per test, all of it
statements sent one by one. `synchronous_commit=off` changed nothing. `?sslmode=disable` in `TL_PG_URL` is NOT the way:
`admin.py` does not read `sslmode`, so `reachable` says no and every Postgres test skips silently.

## Build
1. `tl_adapters/postgres/admin.py`: `reachable`, `_run` and every other `create_engine` go through `engine.split_url`, so `sslmode`
   means the same there as in `make_engine`. No default changes: a URL without `sslmode` behaves as today.
2. Root `conftest.py`: `pg_base_url` adds `sslmode=disable` when the server host is `localhost`, `127.0.0.1` or `::1` and the URL
   names no `sslmode`. Any other host is untouched. The test URL helpers (`database_url`, `schema_url`) keep the parameter.
   Other places that hand `TL_PG_URL` to product code in tests: grep them; use one helper, list them in the report.
3. Never a silent skip: a server that answers without `sslmode` and not with it fails the session with a clear text.
   `just gate-pg` (`dev/gate.sh --postgres`) already checks the cluster is up: let it also set `TL_REQUIRE_POSTGRES=1`.
4. A ready-made schema: measure two ways on this box, keep the faster, delete the other, both numbers in the report:
   (a) replay the default schema's DDL, captured once per session from the real `create_schema`, as ONE multi-statement script;
   (b) one template database per session, then `CREATE DATABASE ... TEMPLATE` per target (dropped after the test).
   Rules, as for the SQLite template (`install_schema_template`): only when `registry is None` and the target is empty; the
   same key and `TL_TEST_SCHEMA_TEMPLATE=0` switch; any failure falls back to the real function. Session-only, in `conftest.py`.
   Keep it only if a test's setup gets at least 0.4 s faster; otherwise stop at step 3 and say so.

## Tests
`tests/tools` or `packages/tl-adapters/tests`: URL cases (each host, sslmode given, options kept); a remote host never loses TLS;
the copied schema equals the real one (tables, columns, types, defaults, constraints, indexes, triggers, functions, compared from
`pg_catalog`); the append-only trigger still refuses in a copy; two targets do not see each other's rows; the fallback.

## Limits
Production connections are not touched: no default, no pool change. No test loosened. Mutants: sentinel plus 4 (host check,
sslmode given wins, copied trigger, silent skip). Gate: `just check`; `just gate-pg packages/tl-adapters/tests` and
`packages/tl-modules/techreg/tests`; `dev/tests`; before and after times for the techreg directory.
