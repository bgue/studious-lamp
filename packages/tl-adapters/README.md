# tl-adapters (`tl_adapters`)

Storage adapters that implement the `tl_core` Protocols: SQLite, PostgreSQL 16 and the object store (`fs` and `s3` backends, ADR-0002). One test suite runs on both databases (§14, §15, §20).

## Public interface
| Symbol | Kind | Purpose |
|---|---|---|
| `tl_adapters.sqlite.engine.make_engine(path)` | function | SQLAlchemy engine: WAL, foreign keys, busy timeout, explicit `BEGIN` / `BEGIN IMMEDIATE` |
| `tl_adapters.sqlite.engine.write_tx`, `read_tx` | context managers | One write (immediate) or read transaction |
| `tl_adapters.sqlite.ledger.SqliteLedger` | class | Append-only `events` table, optimistic concurrency, per-scope hash chain, `append_in(conn, ...)` for a caller's transaction |
| `tl_adapters.sqlite.schema.sql` | resource | The `events` table, index, and triggers that reject UPDATE and DELETE |
| `tl_adapters.sqlite.factory.SqliteUowFactory(path)` | class | One engine, many short units of work (`factory()`, `factory(readonly=True)`, `dispose()`); what long-running workers use |
| `tl_adapters.sqlite.uow.SqliteUnitOfWork`, `open_uow(path, readonly=False)` | class, context manager | Append plus inline projectors in one transaction; publish after commit |
| `tl_adapters.sqlite.factory.SqliteUowFactory(path, bus=None)` | class | For servers: one engine, ledger and `InProcessBus` for the process; `factory(readonly)` (positional or keyword) yields an entered unit of work; `.engine`, `.ledger`, `.bus`; `close()` / `dispose()`. The Postgres factory has the same call shape |
| `tl_adapters.sqlite.uow.create_schema(path)` | function | Events table and every default projector's tables; idempotent |
| `tl_adapters.sqlite.uow.rebuild_projections(path, types=None)` | function | Reset projectors and replay the ledger in one transaction; returns events replayed |
| `tl_adapters.backend.open_backend(target)` -> `DatabaseBackend` | function, class | What a long-running process opens: `backend(readonly)` yields an entered unit of work, `.ledger` and `.bus` are the change feed's two halves, `.read_connection()` a read-only snapshot connection (SQLite `PRAGMA query_only`, Postgres `READ ONLY`), `.engine`, `.display`, `check()`, `close()`. One pooled engine and one in-process bus on Postgres. A wrong host, password or database is a `BackendUnavailableError` that names the target without its password |
| `tl_adapters.backend.ledger_exists(target)`, `connection_failure(target, exc)` | functions | Whether a target holds a ledger (a SQLite file; on Postgres an `events` table in the connection's schema) without creating anything; and a driver error that means "cannot connect" as a `BackendUnavailableError` (entry points print it as one `error:` line) |
| `tl_adapters.db.as_target(text)`, `is_postgres`, `display_target`, `target_key` | functions | A command-line or environment value as a `DbTarget`: `postgresql://`, `postgres://` and `postgresql+pg8000://` (any letter case) stay text after checks (a user name; no unescaped `@`; a supported `sslmode`); any other `scheme://` is a `ValueError` that never repeats the value; the query string is an allow-list (`sslmode`, `options`, `application_name`; `host`, `port`, `password`, `connect_timeout`... are refused); everything else is a `Path`. `display_target` hides the password and shows only `sslmode` and `application_name` values (others become `***`); `target_key` is a stable, password-free name for a ledger (the CLI's session key: `pg:user@host:port/db`, host in lower case, `?options=sha256:<16 hex>` when the schema is scoped) |
| `tl_adapters.db` (`open_uow`, `create_schema`, `rebuild_projections`, `make_engine`, `make_ledger`, `DbTarget`) | module | Picks the adapter from the target: a SQLite path or a `postgresql://` URL. Callers and tests are written once |
| `tl_adapters.postgres.engine.make_engine(url, pooled=False)`, `write_tx`, `read_tx` | function, context managers | Engine with SQLite-shaped result loaders; a write transaction takes the ledger advisory lock first, a read transaction is a read-only snapshot |
| `tl_adapters.postgres.prepared` | module | A long `SELECT` run a second time on a connection stays prepared there (`make_engine` installs it); values travel as binds only. See `TL_PG_PREPARE` below |
| `tl_adapters.postgres.ledger.PostgresLedger` | class | Same behaviour and hash chain as `SqliteLedger`; `events` is append-only (triggers reject UPDATE, DELETE, TRUNCATE); each append sends `NOTIFY tl_events` |
| `tl_adapters.postgres.uow.PostgresUnitOfWork`, `open_uow(url)`, `create_schema(url)`, `rebuild_projections(url)` | class, functions | Same registry order and bus publish as the SQLite unit of work (contract C2) |
| `tl_adapters.postgres.factory.PostgresUowFactory(url)` | class | One pooled engine; `factory()` write unit of work, `factory(readonly=True)` snapshot, `dispose()` |
| `tl_adapters.postgres.notify.NotifyListener(url, wake)` | class | Sets a `threading.Event` after each commit in its schema; pass it to `ChangePoller(wake=...)` |
| `tl_adapters.postgres.engine.split_url` | function | A Postgres URL to a SQLAlchemy URL plus driver arguments: `?options=-csearch_path=...` and `?sslmode=disable\|require\|verify-ca\|verify-full` (any other mode raises `ValueError`; no `sslmode` keeps the driver default) |
| `tl_adapters.postgres.admin` | module | `schema_url`, `create_schema_namespace`, `drop_schema_namespace`, `create_database`, `reachable`: isolate ledgers and tests inside one server |
| `tl_adapters.sqlite.admin.restore_events(conn, events)`, `tl_adapters.postgres.admin.restore_events(conn, events)` | functions | Insert archived events verbatim (seq, ids, times, hashes) into an **empty** `events` table inside the caller's `write_tx`; refuse a non-empty table or seqs that are not gap-free from 1 (`RestoreError`) |
| `tl_adapters.restore.restore_from_archive(store, target, public_key=...)` | function | Verify the archive, check the schema packages, then in one transaction insert, add promoted columns, replay projections and verify against the archive; returns `RestoreResult` (timings, schema hashes, warnings) |
| `tl_adapters.bulk.bulk_insert(conn, table, columns, kinds, rows)` | function | Many rows of one table in chunks: one compiled `INSERT` with `executemany` on SQLite, one bound JSON text and `json_array_elements` with casts on Postgres (535 s against 25 s for 860 000 rows); `kinds` has a letter per column (ADR-0015 section 4) |
| `tl_adapters.archivestore.FsArchiveStore(root)` | class | Write-once `ArchiveStore` on a directory (atomic, fsynced, read-only files, `os.link` publish); independent of the object store |
| `tl_adapters.sqlite.backup.backup_database(source, dest)` | function | Online snapshot with SQLite's backup API: one standalone read-only file; never replaces `dest` |
| `tl_adapters.db.display_target(target)` | function | A target as printable text (a Postgres URL without its password) |
| `tl_adapters._unit.BaseUnitOfWork` | class | The transaction logic both units of work share |
| `tl_adapters.objectstore.fs.FsObjectStore(root, secret=...)` | class | `ObjectStore` on a directory: atomic, fsynced, verified writes; never replaces a `sha256/` key; `file://` presigned URLs with an HMAC token and expiry (`redeem`, `put_via_url`, `get_via_url`); `iter_keys()` |
| `tl_adapters.objectstore.s3.S3ObjectStore(client, bucket, prefix=...)` | class | `ObjectStore` on S3/MinIO through a boto3 client: verify while spooling, then upload; `iter_keys()`; single `put_object` (no multipart in Phase 0) |
| `tl_adapters.objectstore.make_object_store(env=None)` | function | Build the store named by `TL_OBJECT_STORE` (`fs` default, or `s3`) |
| `tl_adapters.objectstore.object_secret(env=None)` | function | Signing secret for upload ids and fs URLs; fails closed (see Configuration) |
| `tl_adapters.queue` (`job_queue_for`, `SqliteJobQueue`, `PostgresJobQueue`) | package | The job queue table `job_queue` on both databases (P1-I3): lease-based claim; `FOR UPDATE SKIP LOCKED` only on Postgres. Operational, not rebuilt from events |

## Depends on / used by
- Depends on: `tl_core`, `sqlalchemy`, `pg8000` (Postgres driver, BSD-3-Clause), `python-ulid`, `boto3` (s3 backend; tests use `moto`, no MinIO).
- Used by: `tl_cli`, `tl_api`, `tl_mcp`, tests, the TUI embedded mode.

## Commands
```
just test packages/tl-adapters
just test tests/property
just test-parity                     # parity-marked tests on SQLite and Postgres, plus the Postgres-only tests
```
Local Postgres: `docs/runbooks/postgres-local-setup.md`.

## Configuration
| Setting or env var | Default | Notes |
|---|---|---|
| Database target | passed by the caller (`TL_DB` or `--db` in the CLI, the API, the TUI, the MCP server and the simulator) | A SQLite file (WAL sidecar files are git-ignored) or a `postgresql://` URL (`?sslmode=`, `?options=-csearch_path=<schema>`); read through `tl_adapters.db.as_target`. Prefer the variable for a URL: it carries the password and a command line is visible in the process list |
| `TL_PG_PREPARE` | unset (on) | `off` keeps every statement unnamed. Set it behind a transaction pooler (one that gives a server session to another client between transactions); left on there, statements fail with errors (26000 "prepared statement does not exist"), not with wrong answers. On: at most 8 statements per connection, about 7 MB of server memory each for confidentiality statements, 56 MB a connection at most (P2-TOOLS-PG4) |
| `TL_PG_URL` | `postgresql://postgres:postgres@localhost:5432/tl_test` | The Postgres server the tests use; they create a throw-away database on it |
| `TL_REQUIRE_POSTGRES` | unset (`just test-parity` sets `1`) | `1` turns "Postgres unreachable" from a skip into a failure |
| `--adapters` (pytest) | `sqlite` | `sqlite,postgres` runs every test that uses the `new_db` / `db` / `adapter` fixtures on both |
| `TL_OBJECT_STORE` | `fs` | `fs` or `s3` |
| `TL_OBJECT_ROOT` | `./dev/data/objects` | Root of the `fs` store (git-ignored under `dev/data/`) |
| `TL_OBJECT_SECRET` | none | Required outside dev. Signs upload ids and fs presigned URLs; rotating it invalidates open uploads |
| `TL_ENV` | unset (`just` exports `dev`) | `dev` allows the public dev secret when `TL_OBJECT_SECRET` is unset; anything else fails closed |
| `TL_S3_BUCKET`, `TL_S3_PREFIX`, `TL_S3_ENDPOINT` | none | `s3` only; `TL_S3_ENDPOINT` points at MinIO. Credentials come from the usual AWS variables |

## Postgres behaviour worth knowing
- Writers queue on one advisory lock (like SQLite's write lock) and fail with a lock timeout after 10 s; readers never wait; `seq` has no gaps.
- Rows come back SQLite-shaped (canonical JSON text, ISO UTC timestamps, 0/1 booleans). Text columns are byte-ordered (`COLLATE "C"`).
- `LOWER()` folds ASCII letters only on both adapters (generated Postgres `TEXT` columns are `COLLATE "C"`), so case-insensitive matching of `É` against `é` fails identically on both; `tests/parity/test_text_folding.py` pins it.
- Edge cases of Postgres JSON columns (`cur_*` tables; ledger payloads are TEXT and unaffected): a float of 1e16 or more is stored as a whole number and reads back as an integer, `-0.0` reads back as `0.0`, and a NUL character in a string is rejected (SQLite accepts it). A pset number (`cur_pset_values.value_num`) is normalised by the projector, so `-0.0` is stored as `0.0` on both adapters (`tests/parity/test_negative_zero.py`).
- Errors: a busy write lock raises `LockTimeoutError`; a deadlock or serialization failure raises `RetryableTransactionError` (`LockTimeoutError` is one); nothing was written in either case and the command may be run again.
- The API, TUI, MCP server, simulator and `tl` commands open either database through `tl_adapters.db` / `tl_adapters.backend` (P1-I0 workstream B; runbook `docs/runbooks/run-on-postgres.md`). Not done: `tl migrate` is filed as `docs/tickets/P0-I5/T99-migrate-sqlite-to-postgres.md` (needs a human); LISTEN/NOTIFY wake-ups (`NotifyListener`) exist but no service wires them, so cross-process updates arrive by the 0.25 s poll.

## Rules specific to this package
See `AGENTS.md` in this directory.

## Status
Introduced in P0-I1. `open_backend`, `as_target`, `ledger_exists` and the SQLite read-only snapshot: P1-I0 workstream B (decisions in `docs/tickets/P1-I0/README-B.md`). Postgres adapter and parity suite: P0-I5 workstream A (decisions in `docs/tickets/P0-I5/README-A.md`). Previous interface change: P0-I4 workstream B (object store backends; decisions in `docs/tickets/P0-I4/README-B.md`). Recovery: `docs/runbooks/object-store-reconciliation.md`. P0-I3 added no interface: `create_schema` and `rebuild_projections` pick up the link, numbering and workflow projectors from `default_registry`. Archive store, restore, `restore_events` and the SQLite snapshot added in P0-I7 workstream A. Runbooks: `docs/runbooks/restore-from-archive.md`, `docs/runbooks/sqlite-backup-and-litestream.md`, `docs/runbooks/pgbackrest-restore.md`.
