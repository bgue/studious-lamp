# SP1 Postgres tests: no TLS on the loopback, a ready-made schema

Deviations first:
- `dev/gate.sh` is unchanged: `--postgres` already exports `TL_REQUIRE_POSTGRES=1`. `conftest.py` is gates class:
  owner approved in chat 2026-12-23.
- The template is used for `new_db`/`db` targets only, and each of those is now a schema in a database of its own
  (CREATE DATABASE TEMPLATE can do no less). `pg_db` stays a schema of the session database: in its own database the
  tests of another schema's NOTIFY and of a repeatable-read server default would pass without testing anything.
- Four adapter test files changed (`test_backend`, `test_postgres_admin`, `_collation`, `_ledger`): they cut or
  extended the URL text, or gave it to `create_engine`, which `?sslmode=disable` breaks. No assertion was loosened.
- One red, on the base and not touched here: `tests/kit/test_s5_moves.py:73` fails
  `dev/tests/test_no_cross_dir_sys_path.py`.

## Built
- `admin.py`: every engine goes through `split_url`; an unsupported `sslmode` makes `reachable` answer False.
- `conftest.py`: fixture `pg_server_url` (loopback gets `sslmode=disable`; a server that answers only without it fails
  with a text that names the host, never the password); `PgTargets`; the wrapper on `postgres.uow.create_schema`.
  `TL_TEST_SCHEMA_TEMPLATE=0` gives the old layout (schema targets, real function).
- `TL_PG_URL` users now on the helper: `pg_base_url`, `test_postgres_admin`, `test_postgres_collation`. Not changed:
  `tl-mcp/tests/conftest.py` `dev_pg_target` (the dev guard refuses `sslmode`, the test would skip), `tests/bench`
  (already disables TLS), `tl_testkit/materials/acc_s5,s6`, `dev/accept`, `dev/demos` (scripts).

## Which schema way won
| one schema, median of 12, load about 4 | time |
|---|---|
| real `create_schema` (571 statements, no TLS) | 0.765 s |
| (a) the same DDL as one script | 0.734 s (0.03 s faster: the server's DDL work, not round trips) |
| (b) `CREATE DATABASE ... TEMPLATE` | 0.067 s, plus 0.086 s drop |

(b) kept, (a) deleted. In the fixtures (`test_set_class.py`, Postgres, both without TLS): setup 0.98 s -> 0.45 s per
test, teardown 0.19 s -> 0.04 s, file 108.6 s -> 85.6 s (31 tests; the switch off and on).

## Before and after, `packages/tl-modules/techreg/tests` through `just gate-pg`
| run | tests | time | load average |
|---|---|---|---|
| before (base) | 287 passed | 914.76 s | about 4.4 |
| after | 287 passed | 369.72 s | 1.2 at start, 2.6 at end |

The load differs, so 2.5 times overstates the gain. A rerun of the base under the same load waited 40 minutes for a
test slot and was cancelled.

## Checks
- `just check`: ruff, format, pyright, generate, pins pass; red at `tl_schema.compat` (Permit.Requested, owner-held).
  By hand: `openapi --check` red (owner-held), `openapi --compat` and licences pass.
- `just gate-pg packages/tl-adapters/tests dev/tests`: 793 passed, 1 failed (the base red above).
- `just gate-pg packages/tl-modules/techreg/tests`: PASS, 287 passed.
- Extra, plain pytest with both adapters: restore, API main, CLI restore/target/action, `tests/auth`, all of
  `tl-mcp/tests`: 1438 passed, 1 skipped (no IPv6 loopback). The full parity suite was not run.

## Mutants (on `conftest.py`, run against `test_postgres_test_setup.py`)
Sentinel (no `sslmode` added) killed, 7 tests. Host check removed: killed (5). Given `sslmode` overridden: killed (2).
Trigger dropped in the copy: killed (2). Silent skip: killed (1). 4/4, no survivors.

## To watch
- Each `DROP DATABASE` asks the shared cluster for a checkpoint; there are two per `new_db` target. Under heavy
  writes by other sessions that may cost more than measured here.
- A target with an open connection costs about 5 s (the drop waits), then the real function builds it.
- `dev/lib/heavy.sh`: a run that finds both slots busy waits for slot 1 only, even when slot 2 frees first.

## Blocked
Nothing.
