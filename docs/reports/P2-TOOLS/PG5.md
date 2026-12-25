# P2-TOOLS-PG5 report: no just-in-time compiling on our Postgres connections

**Not merged (orchestrator, 2026-12-25).** The reason was 383 ms against 138 ms for a page of 1,000, measured before P2-TOOLS-PG4. With named statements
the gain is 0 to 24 % on the demo and none on a large ledger, where two list pages were 6 and 7 % slower. The patch is kept below; measure again
when the hidden statement changes (HSQL-S2).

## Deviations
1. Large-ledger projection rebuild: one run a side, not a median of 5 (about 12 minutes a run).
2. Rows were read as `odoyle`, the report as `lhartmann`; report and lake export were called in process (no CLI start, no XER step).
3. No report row on the large ledger (the spec sizes it at 2,000 welds). One test added after mutant 4; tests also run directly once.
## Measured (median ms, jit on -> off)
Demo P200: 4,616 records, 18,888 events. Large: 54,116 records (51,500 welds), 216,888 events. `ANALYZE` first.
Warm pooled connection, on and off alternating, median of 5. Load 4.5 to 8 on 4 cores (other builders).

| Row | Demo | Large |
|---|---|---|
| register list page, 100 | 159 -> 121 (-24%) | 710 -> 721 (+2%) |
| register list page, 500 | 118 -> 107 (-9%) | 828 -> 880 (+6%) |
| records list, 100 (extra) | 66 -> 65 (-2%) | 36 -> 36 (0%), see below |
| records list, 500 (extra) | 155 -> 148 (-4%) | 217 -> 231 (+7%) |
| record page | 436 -> 423 (-3%) | 367 -> 353 (-4%) |
| history, 50 events | 35 -> 36 (+1%) | 48 -> 46 (-3%) |
| technical-register report, 2,089 rows | 1425 -> 1277 (-10%) | not asked |
| lake export, all events | 10014 -> 9114 (-9%) | 95760 -> 91544 (-4%) |
| projection rebuild (s) | 54.4 -> 55.7 (+2%) | 731 -> 715 (-2%) |

No row is more than 10 % slower with jit off, so step 2 was built.
Repeated outliers (table shows the repeat): large records 100 first +28%, then -16/-20/0%; large history +12%, then +11/-4/-3%;
demo history +9% then +1%; demo records 500 +7% then -4%.
## How the setting is made
`_set_jit_off` in `postgres/engine.py`, on `connect`: autocommit on, `SET jit = off`, autocommit back (one round trip a connection).
A session value outside a transaction survives a rollback and the pool reset. Not a startup parameter: a pooler can refuse one it
does not know. Tested with a new `LOGIN` role with no other right (the runbooks name no narrower one). The database is not changed.
`admin.py` and `notify.py` open their own connections, unchanged. Behind a transaction pooler: see `run-on-postgres.md`.
## Gates
- `just check`: passed (under the pyright lock).
- `just gate-pg packages/tl-adapters/tests tests/services`: 1679 passed, PASS.

## Tests and mutants
`packages/tl-adapters/tests/test_postgres_jit.py` (10, pooled and `NullPool`). Sentinel (call removed): 8 of 8 failed.
No autocommit: 4 failed. `SET LOCAL`: 8 failed. Autocommit not restored: survived, test added, then 2 failed.
## Blocked
Nothing.

## The patch (tests: ten cases, as above, to be written again)
```diff
diff --git a/packages/tl-adapters/src/tl_adapters/postgres/engine.py b/packages/tl-adapters/src/tl_adapters/postgres/engine.py
index e444737b0..77a7897d4 100644
--- a/packages/tl-adapters/src/tl_adapters/postgres/engine.py
+++ b/packages/tl-adapters/src/tl_adapters/postgres/engine.py
@@ -11,6 +11,9 @@ The driver is configured so rows look like SQLite's to ``tl_core``: JSON columns
 come back as canonical text (timestamps in the ``iso_utc`` form), booleans as 0/1 and sums of
 integers as ints. Dialect differences stay in this package.
 
+Just-in-time compiling is off on every connection (P2-TOOLS-PG5): the confidentiality statement has
+a high estimated cost and little work, so compiling it can take longer than running it.
+
 The driver is pg8000 (BSD-3-Clause); see ``docs/adr/0006-dependency-licences.md``.
 """
 
@@ -139,6 +142,20 @@ def split_url(url: str) -> tuple[URL, dict[str, Any]]:
     return parsed, connect_args
 
 
+def _set_jit_off(dbapi_connection: Any) -> None:
+    """``jit = off`` for the session, set outside a transaction so no rollback undoes it.
+
+    Not a startup parameter: a connection pooler can refuse a connection that names one it does not
+    know. ``jit`` is a user setting, so every role may set it.
+    """
+    autocommit = dbapi_connection.autocommit
+    dbapi_connection.autocommit = True
+    cursor = dbapi_connection.cursor()
+    cursor.execute("SET jit = off")
+    cursor.close()
+    dbapi_connection.autocommit = autocommit
+
+
 def make_engine(url: str, *, pooled: bool = False) -> Engine:
     """An engine for the database at ``url`` (``postgresql://user:password@host:port/name``).
 
@@ -166,6 +183,7 @@ def make_engine(url: str, *, pooled: bool = False) -> Engine:
         dbapi_connection.register_in_adapter(_OID_TIMESTAMPTZ, _iso_timestamptz)
         dbapi_connection.register_in_adapter(_OID_BOOL, _int_bool)
         dbapi_connection.register_in_adapter(_OID_NUMERIC, _number)
+        _set_jit_off(dbapi_connection)
 
     @event.listens_for(engine, "handle_error")
     def _classify(context: ExceptionContext) -> Exception | None:
```
