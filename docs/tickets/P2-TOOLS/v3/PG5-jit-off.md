# P2-TOOLS PG5: no just-in-time compiling on our Postgres connections   kind: piece   review: full
Base: `p2/register`. Branch `p2/tools-pg5`, worktree `/home/user/wt/tools-pg5`. Implementer: `builder`. About 15 production lines.

## Why
Postgres compiles a statement when its estimated cost passes `jit_above_cost`. The confidentiality statement has a high estimate
and little work, so it is compiled for longer than it runs: a page of 1,000 took 383 ms with it and 138 ms without
(`docs/reports/P2-PROCESS-V3/HSQL-S2-spike.md`).

## Step 1: measure first, then decide
On a demo-size ledger and on one of at least 50,000 records (load by script, then `ANALYZE`), jit on and off, median of 5 on a warm pooled connection:
register list page of 100 and of 500, record page, history of a record with 50 events, `tl report technical-register` with 2,000 welds,
the lake export, a projection rebuild. A table in the report.
Build step 2 only if no row gets more than 10 % slower with jit off. One that does: stop and report the table.

## Step 2
`tl_adapters/postgres/engine.py`: jit off for every connection this module opens, pooled or not, set in the way that survives a rollback
and a pool reset (a connection option or a session setting outside a transaction; say which and why). The database's own setting is not changed.
A role that may not set it is not an error (jit is a user setting; prove it with the least-privileged role the runbook has).
Behind a transaction pooler a session setting may not hold: one line in `docs/runbooks/run-on-postgres.md`.
Tests: `SHOW jit` is off on a new connection, after a rollback, after the pool gave the connection back, and for `NullPool`.

## Allowed paths
`packages/tl-adapters/src/tl_adapters/postgres/engine.py`, `packages/tl-adapters/tests/`, `packages/tl-adapters/README.md`,
`docs/runbooks/run-on-postgres.md`, `docs/build-spec/DEFERRED.md` (take the row out), `docs/reports/P2-TOOLS/PG5.md` (40 lines at most).
## Gates
`just check`; `just gate-pg packages/tl-adapters/tests tests/services`. Mutant: the setting removed.
