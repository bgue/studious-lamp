# PG4 long statements stay prepared on a Postgres connection   kind: piece   review: full + security   base: p2/register   branch: p2/tools-pg4

Every read of one record asks `confidentiality.is_hidden`, an 18 KB statement. On Postgres it costs about 65 ms, on SQLite 0.2 ms. Measured on a demo
ledger (2026-12-25, 40 ids): run 1 ms, plan 15 ms, about 10 ms in `pg8000.dbapi.convert_paramstyle` (it walks the text character by character in Python on each
call), the rest parsing on the server and the driver's extra round trip. The same statement kept prepared: 0.8 ms, same answers. `CreateTravelers` of
100 items spends 13 of its 25 s there. PG3 built this once and dropped it: values were quoted into the text of `EXECUTE`, and an eviction bug (`docs/reports/P2-TOOLS/PG3.md`
line 3, which names this piece: "protocol-level named statements").

## Do
1. In `tl_adapters/postgres/` (a new module, hooked in `make_engine`): a `do_execute` listener. A statement qualifies when it is a `SELECT` or `WITH ... SELECT`, has parameters and is at least 4,000 characters.
   Every other statement takes the driver's path, unchanged.
2. A qualifying statement seen for the second time on a connection is prepared there with pg8000's own `CoreConnection.prepare_statement`, and from then on run with `execute_named`: values travel as binds.
   **No value is ever written into SQL text.** The first time it runs as today, so a text used once costs nothing more.
3. The key is the exact text and the parameter type oids. At most 32 statements on a connection; when full, later ones run as today. **Nothing is evicted or renamed.** The state lives with the driver connection and dies with it.
4. The text with `$n` placeholders is computed once for each text (a bounded process-wide cache; thread safe).
5. The cursor behaves as after `Cursor.execute`: begins the transaction the same way, `description`, `rowcount`, `fetch*`, `setinputsizes` consumed, the registered input adapters (`_canonical_json`, booleans, numerics, timestamps) applied.
6. Closed on doubt: when a driver attribute this uses is missing, the listener is not installed and one warning is logged; a test fails then, so an upgrade of pg8000 is noticed.
7. A switch `TL_PG_PREPARE=off` for a deployment behind a pooler that shares connections between transactions (named statements break there). Say it in the Postgres runbook or the adapter README, with the memory one connection takes (measure 32 prepared hidden statements).

## Must hold (tests, Postgres; beside `test_postgres_poisoned_connection.py`)
- The same rows, types and `description` with and without, for: the hidden statement in all its forms (`is_hidden`, `hidden_among`, `not_hidden`, `not_hidden_each`), NULL binds, booleans, JSON, numerics, timestamps, an empty result, a quote, a backslash, a `%`, a `$1` and a newline in a value.
- Two viewers on one connection, one after the other, each get their own answers (viewer values are binds or part of the text; prove which). A record whose class changes between two runs answers by the new class. Clearance given and taken between two runs too.
- Generic plan: still by index at ledger scale (`tests/perf` pattern), and the answers equal.
- After a rolled-back transaction, after an error in the statement itself, after DDL on a table it reads (projection rebuild: drop and create, add column), after a `SET search_path`: right answers or the driver's ordinary error, never another statement's rows. A failed prepare leaves no half-registered entry.
- An encode error (lone surrogate) drops the connection as today. A pooled connection given back and taken by another thread works. Statement 33 runs unprepared.
- `write_tx`, `read_tx`, lock timeout and the named errors of `_classify` unchanged.
- The number of round trips or statements the existing tests count does not change (they count SQLAlchemy events).

## Measure and report
Before and after, same box: `is_hidden` ms each; `CreateTravelers` 15 and 100 when that branch is merged (else a script of 100 `CreateTraveler`); one api confidentiality walk case; the seconds of `just gate-pg tests/services` and of `just gate-pg packages/tl-modules/route/tests`; server memory of a connection. If `is_hidden` is not under 3 ms, stop and report.

## Rules
Allowed paths: `packages/tl-adapters/src/tl_adapters/postgres/**`, `packages/tl-adapters/tests/**`, `packages/tl-adapters/README.md` or the Postgres runbook, `docs/reports/P2-TOOLS/PG4.md`. **`tl_core/confidentiality.py`, its cap and its tests are not touched.** No new dependency; no change of pool sizes or server settings.
Gate: `just check` (under the pyright lock), `just pins`; `just gate` and `just gate-pg` on tl-adapters, tests/services, route; `just gate-pg` on the api and mcp confidentiality walks and tests/query, one part at a time (background jobs end at 2 h).
Mutants: sentinel plus 5 (values quoted into the text; key without the oids; key without the text; entry kept after a failed prepare; listener ignores the switch).
Report <= 60 lines, deviations first. Prefix `P2-TOOLS-PG4:`.
